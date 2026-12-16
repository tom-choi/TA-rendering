using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace Meridian
{
    /// Analytic damped springs in the moving joint frame. No idle oscillator.
    public sealed class Compliance
    {
        [Serializable] class Library { public Profile[] profiles; }
        [Serializable] class Profile { public Region[] parts; }
        [Serializable] class Region
        {
            public string key;
            public float[] limits;
            public float hz,damping,gain,inward,squash;
        }
        sealed class Mass
        {
            public Region region;
            public Transform bone,tip;
            public Vector3 bind,scale,tipBind,anchor,speed,offset,velocity,delay;
            public Vector3 local;
            public float height;
            public void Reset()
            {
                bone.localPosition=bind;
                bone.localScale=scale;
                if(tip)tip.localPosition=tipBind;
                anchor=bone.position;
                speed=offset=velocity=delay=local=Vector3.zero;
                height=1;
            }
            public void Step(float dt)
            {
                var p=region;
                var next=bone.parent.TransformPoint(bind);
                if((next-anchor).sqrMagnitude>.16f*.16f){Reset();return;}
                var current=(next-anchor)/dt;
                velocity-=(current-speed)*p.gain;
                speed=current;
                anchor=next;
                float omega=2*Mathf.PI*p.hz;
                float drag=omega*p.damping;
                float wd=Mathf.Sqrt(omega*omega-drag*drag);
                float decay=Mathf.Exp(-drag*dt);
                float c=Mathf.Cos(wd*dt),s=Mathf.Sin(wd*dt)/wd;
                var u=offset*(c+drag*s)+velocity*s;
                velocity=decay*(velocity*(c-drag*s)-offset*(omega*omega*s));
                var frame=bone.rotation;
                local=Quaternion.Inverse(frame)*(decay*u);
                // Local Y is the outward normal. Make the backstop shallower
                // than the outward excursion to respect the rib cage.
                var inverse=new Vector3(1000/p.limits[0],1000/(local.y<0?p.inward:p.limits[1]),1000/p.limits[2]);
                float size=Vector3.Scale(local,inverse).magnitude;
                if(size>1)
                {
                    local/=size;
                    var normal=frame*Vector3.Scale(Vector3.Scale(local,inverse),inverse).normalized;
                    velocity-=normal*Mathf.Max(0,Vector3.Dot(velocity,normal));
                }
                offset=frame*local;
                delay=Vector3.Lerp(delay,local,1-Mathf.Exp(-27*dt));
                height=1+p.squash*local.z*inverse.z;
                float cross=1/Mathf.Sqrt(height);
                bone.position=anchor+offset;
                bone.localScale=Vector3.Scale(scale,new Vector3(cross,cross,height));
                if(tip)tip.localPosition=tipBind+.42f*(delay-local);
                if(!float.IsFinite(size)||Mathf.Abs(height*cross*cross-1)>.00001f)
                    throw new InvalidOperationException(bone.name+" response");
            }
        }
        readonly List<Mass> parts=new();
        public int Count=>parts.Count;
        public float PeakMM {get;private set;}
        public Compliance(int model,Dictionary<string,Transform> bones)
        {
            var profile=JsonUtility.FromJson<Library>(Resources.Load<TextAsset>("Compliance").text).profiles[model];
            foreach(var p in profile.parts)
            foreach(string side in new[]{".L",".R"})
            {
                var b=bones[p.key+side];
                var tip=p.key=="Breast"?bones["BreastTip"+side]:null;
                parts.Add(new Mass {bone=b,tip=tip,region=p,bind=b.localPosition,scale=b.localScale,
                    tipBind=tip?tip.localPosition:Vector3.zero});
            }
        }
        public void Reset()
        {
            PeakMM=0;
            foreach(var mass in parts)mass.Reset();
        }
        public void Step(float dt)
        {
            if(dt<=0||dt>.12f){Reset();return;}
            foreach(var mass in parts)
            {
                mass.Step(dt);
                PeakMM=Mathf.Max(PeakMM,mass.local.magnitude*1000);
            }
        }
        public void Record(TextWriter output,int frame)
        {
            foreach(var part in parts)
            {
                var d=part.local*1000;
                output.WriteLine(string.Format(CultureInfo.InvariantCulture,"{0},{1},{2:F5},{3:F5},{4:F5},{5:F7}",
                    frame,part.bone.name,d.x,d.y,d.z,part.height));
            }
        }
    }
}
