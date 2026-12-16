using System;
using System.Collections.Generic;
using UnityEngine;

namespace Meridian
{
    // Damped Verlet prediction, fixed link length, cone stop and moving capsules.
    public sealed class SpringChains
    {
        [Serializable] class Contacts { public Profile[] profiles; }
        [Serializable] class Profile { public Shape[] volumes; }
        [Serializable] class Shape { public string bone; public float[] a,b; public float r; }
        sealed class Capsule
        {
            public Transform joint;
            public Vector3 localA,localB,a,axis;
            public float radius,invLengthSq;
            public void Follow()
            {
                a=joint.TransformPoint(localA);
                axis=joint.TransformPoint(localB)-a;
                invLengthSq=1f/axis.sqrMagnitude;
            }
            public Vector3 Separation(Vector3 p)
            {
                var d=p-a;
                return d-Mathf.Clamp01(Vector3.Dot(d,axis)*invLengthSq)*axis;
            }
        }
        sealed class Link
        {
            public Transform bone,tip;
            public Quaternion bind;
            public Vector3 previous,now;
            public float length,limit,stiffness,drag;
            public float[] radii;
        }
        readonly List<Link> links=new();
        readonly List<Capsule> capsules=new();
        readonly int[] nearby;
        float lastDt;
        public Compliance Tissue {get;}
        public int Count => links.Count;
        public int CapsuleCount => capsules.Count;
        public float PeakDegrees {get;private set;}
        public float PeakStretch {get;private set;}
        public float PeakResidualMM {get;private set;}
        public int Projections {get;private set;}
        public string WorstContact {get;private set;}
        public SpringChains(Transform root,int model,Dictionary<string,Transform> bones)
        {
            Tissue=new Compliance(model,bones);
            var profile=JsonUtility.FromJson<Contacts>(Resources.Load<TextAsset>("Contacts").text).profiles[model];
            foreach(var shape in profile.volumes)
            {
                var joint=bones[shape.bone];
                // The shared file stores millimetres in Blender armature axes.
                Vector3 Local(float[] p)=>joint.InverseTransformPoint(root.TransformPoint(
                    new Vector3(-p[0],p[2],-p[1])*.001f));
                var c=new Capsule {joint=joint,localA=Local(shape.a),localB=Local(shape.b),radius=shape.r*.001f};
                c.Follow();
                capsules.Add(c);
            }
            nearby=new int[capsules.Count];
            foreach(var b in root.GetComponentsInChildren<Transform>(true))
            {
                if(!b.name.StartsWith("Spring_")||b.childCount==0) continue;
                var tip=b.GetChild(0);
                if(!tip.name.StartsWith("Spring_"))continue;
                string key=b.name.ToLowerInvariant();
                bool cloth=key.Contains("cape")||key.Contains("strap")||key.Contains("ribbon");
                bool fitted=key.Contains("shoulder")||key.Contains("strap")||key.Contains("hip_ribbon")||
                    key.Contains("chest_ribbon")||key.Contains("hair_side");
                bool longHair=key.Contains("hair_long")||key.Contains("hair_rear")||
                    key.Contains("hair_bang_outer")||key.Contains("hair_outer");
                bool small=key.Contains("bang")||key.Contains("collar")||key.Contains("bell")||key.Contains("bowloop");
                bool bob=key.Contains("bob_")||key.Contains("sidehair");
                bool tail=key.StartsWith("spring_tail_");
                int segment=tail?int.Parse(key.Substring(key.Length-2)):0;
                bool centre=key.Contains("cape_center")||key.Contains("inner");
                bool panel=model==2 && key.StartsWith("spring_cape_");
                float len=(tip.position-b.position).magnitude;
                if(len<.0001f) continue;
                // Protect the rest offsets of pins mounted inside a broad proxy.
                var radii=new float[capsules.Count];
                for(int j=0;j<radii.Length;j++)
                {
                    var c=capsules[j];
                    radii[j]=Mathf.Max(0,Mathf.Min(c.radius+(tail && segment>=6?.036f:cloth?.012f:.006f),c.Separation(tip.position).magnitude-.001f));
                }
                float cap=small?5:cloth?9:12;
                if(key.EndsWith("anchor"))cap=2;
                if(fitted)cap=Mathf.Min(cap,4.5f);
                if(panel)cap=Mathf.Min(cap,3.2f);
                if(longHair)cap=Mathf.Min(cap,2.35f);
                if(centre)cap=Mathf.Min(cap,5);
                if(tail)cap=Mathf.Min(cap,segment<=4?3.5f:5.5f);
                if(bob)cap=Mathf.Min(cap,5.5f);
                if(key.Contains("chest_ribbon") && key.EndsWith("_01"))cap=1.5f;
                links.Add(new Link {bone=b,tip=tip,length=len,bind=b.localRotation,radii=radii,
                    limit=cap*Mathf.Deg2Rad,stiffness=tail?212:fitted?235:longHair?258:small?226:cloth?105:149,
                    drag=tail?14:fitted?14:longHair?13:small?12:cloth?9.6f:10.4f});
            }
            Reset();
        }
        public void Reset()
        {
            Tissue.Reset();
            foreach(var l in links)
            {
                l.bone.localRotation=l.bind;
                l.previous=l.now=l.tip.position;
            }
            lastDt=PeakStretch=PeakDegrees=PeakResidualMM=0;
            Projections=0;
            WorstContact="";
            foreach(var c in capsules)c.Follow();
        }
        public void Step(float seconds,float time,float wind)
        {
            Tissue.Step(seconds);
            int steps=Mathf.Clamp(Mathf.CeilToInt(seconds*90),1,6);
            float dt=Mathf.Clamp(seconds/steps,.00001f,1/60f);
            foreach(var c in capsules)c.Follow();
            for(int i=0;i<steps;i++)
            {
                float t=time-(steps-1-i)*dt;
                float ratio=lastDt>0?Mathf.Min(2,dt/lastDt):1;
                lastDt=dt;
                foreach(var l in links)
                {
                    float decay=Mathf.Exp(-l.drag*dt)*ratio;
                    l.bone.localRotation=l.bind;
                    var root=l.bone.position;
                    var goal=l.tip.position;
                    var axis=(goal-root).normalized;
                    var force=new Vector3(Mathf.Sin(t*4+2*root.y),-.15f,Mathf.Cos(3*t+root.x*7)*.49f);
                    Vector3 next=l.now+(l.now-l.previous)*decay
                        +((goal-l.now)*l.stiffness+force*(l.length*wind))*dt*dt;
                    int count=0;
                    for(int j=0;j<capsules.Count;j++)
                    {
                        float reach=l.radii[j]+l.length*(28*Mathf.Deg2Rad)+.001f;
                        if(capsules[j].Separation(goal).sqrMagnitude<reach*reach)nearby[count++]=j;
                    }
                    var direction=axis;
                    for(int k=0;k<24;k++)
                    {
                        // Contact can exceed the soft swing limit, within the hard stop.
                        // RotateTowards snaps very small angles to the starting
                        // vector. Preserve sub-degree contact corrections verbatim.
                        float stop=k==0?l.limit:28*Mathf.Deg2Rad;
                        direction=(next-root).normalized;
                        if(direction.sqrMagnitude<.99f)direction=axis;
                        else if(Vector3.Dot(axis,direction)<Mathf.Cos(stop))
                            direction=Vector3.RotateTowards(axis,direction,stop,0);
                        next=root+direction*l.length;
                        float depth=0;
                        for(int q=0;q<count;q++)
                        {
                            int j=nearby[q];
                            var sep=capsules[j].Separation(next);
                            // Keep a five-micron solve margin for transform rounding.
                            float radius=l.radii[j]+.000005f;
                            if(sep.sqrMagnitude>=radius*radius)continue;
                            float d=radius-sep.magnitude;
                            depth=Mathf.Max(depth,d);
                            if(k<23)
                            {
                                // Solve the intersection of the link sphere and
                                // the contact sphere around the nearest axis point.
                                var centre=next-sep-root;
                                float distance=centre.magnitude;
                                float r=l.length,clear=radius+.00002f;
                                float cosine=Mathf.Clamp((r*r+distance*distance-clear*clear)/
                                    Mathf.Max(1e-10f,2*r*distance),-1,1);
                                var u=centre.normalized;
                                var tangent=Vector3.ProjectOnPlane(next-root,u);
                                if(tangent.sqrMagnitude<1e-10f)
                                    tangent=Vector3.Cross(u,Mathf.Abs(u.y)<.8f?Vector3.up:Vector3.right);
                                next=root+r*(u*cosine+tangent.normalized*Mathf.Sqrt(1-cosine*cosine));
                                Projections++;
                            }
                        }
                        if(depth==0)break;
                    }
                    l.previous=l.now;
                    var turn=Vector3.Cross(axis,direction);
                    float angle=Mathf.Atan2(turn.magnitude,Vector3.Dot(axis,direction))*Mathf.Rad2Deg;
                    if(turn.sqrMagnitude>1e-10f)
                        l.bone.rotation=Quaternion.AngleAxis(angle,turn.normalized)*l.bone.rotation;
                    l.now=l.tip.position;
                    for(int q=0;q<count;q++)
                    {
                        int j=nearby[q];
                        float error=(l.radii[j]-capsules[j].Separation(l.now).magnitude)*1000;
                        if(error<=PeakResidualMM)continue;
                        PeakResidualMM=error;
                        WorstContact=l.bone.name+"/"+capsules[j].joint.name;
                    }
                    PeakDegrees=Mathf.Max(PeakDegrees,angle);
                    PeakStretch=Mathf.Max(PeakStretch,Mathf.Abs((l.now-root).magnitude-l.length));
                }
            }
        }
    }
}
