using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using UnityEngine;

namespace Meridian
{
    // Shared anatomical coordinates with the Blender arm solver.
    [Serializable] public sealed class PressureProfile
    {
        [Serializable] class Profiles { public PressureProfile[] profiles; }
        public static PressureProfile Read(int model) =>
            JsonUtility.FromJson<Profiles>(Resources.Load<TextAsset>("Pressure").text).profiles[model];

        public float azimuth,tilt,sweep,reach,along,height,rate,damping;
        public float[] bend;
        static Quaternion Y(float angle)=>Quaternion.AngleAxis(angle,Vector3.forward);
        static Quaternion Z(float angle)=>Quaternion.AngleAxis(angle,Vector3.down);
        public Vector3 Normal=>Z(azimuth)*Vector3.left;
        public Vector3 View=>Z(azimuth)*Vector3.forward;
        public void Target(float t,Vector3 hip,out Vector3 wrist,out Vector3 pole,out Quaternion palm)
        {
            t=Mathf.Repeat(t,2.4f);
            float Ease(float start,float length)=>Mathf.SmoothStep(0,1,(t-start)/length);
            float press=Ease(0,.47f)-.14f*Ease(.71f,.27f)+.14f*Ease(.99f,.28f)-Ease(1.42f,.16f);
            float glide=Ease(.34f,1.01f)-Ease(1.67f,.73f);
            bool shortArm=azimuth<-45;
            hip.y=height*.001f;
            wrist=hip+Z(azimuth)*new Vector3(-reach-(shortArm?25:47)*(1-press),
                       (shortArm?13:22)*glide,-along+11*glide)*.001f;
            pole=new Vector3(-.95f,0,shortArm?-.28f:-.78f);
            palm=Z(azimuth)*Y(90+tilt-6*(1-press))*Z(sweep);
        }
        static readonly float[] fan={0,4,1,-2,-7};
        public Quaternion Finger(int digit,int joint)
        {
            float pitch=joint==0?0:digit==0?joint*6:joint==1?13:21;
            return Y(bend[digit]+pitch)*Z(fan[digit]);
        }
    }

    /// Post-skin, unilateral contact. The hand collider is sampled directly
    /// from the posed glove. The same mesh is sent to the SRP and the BVH probe.
    public sealed class PadContact : IDisposable
    {
        readonly SkinnedMeshRenderer body;
        readonly MeshRenderer surface;
        readonly PressureProfile profile;
        readonly Vector3 normal,tangent;
        readonly int[] patch,hand,triangles;
        readonly List<Vector3> points=new(),normals=new();
        readonly Vector3[] pads;
        readonly Vector2[] compression;
        readonly Vector3[] basis,areaNormal;
        readonly float[] x,velocity,area,indent,lip,depth,fade;
        readonly Mesh mesh=new Mesh {name="Evaluated contact"};
        public Mesh Current=>surface.enabled?mesh:null;
        float peak,load,crest,volume,returned,core;
        public string Metrics=>string.Format(CultureInfo.InvariantCulture,
            "{0:F6},{1:F6},{2:F6},{3:F6},{4:F6},{5:F6}",
            load*1000,peak*1000,crest*1000,volume*1e6f,returned*1e6f,core*1000);

        public PadContact(Performer actor,float wrist,float hip)
        {
            profile=actor.pressure;
            body=actor.GetComponentsInChildren<SkinnedMeshRenderer>().Single(r=>r.name=="Body");
            var proxy=new GameObject("Contact surface",typeof(MeshFilter),typeof(MeshRenderer));
            proxy.hideFlags=HideFlags.DontSave;
            proxy.transform.SetParent(body.transform,false);
            surface=proxy.GetComponent<MeshRenderer>();
            surface.sharedMaterials=body.sharedMaterials;
            surface.enabled=false;
            mesh.MarkDynamic();
            proxy.GetComponent<MeshFilter>().sharedMesh=mesh;
            normal=profile.Normal;
            tangent=-profile.View;
            var source=body.sharedMesh;
            var xy=source.uv2;
            var y=source.uv3;
            compression=new Vector2[xy.Length];
            var rest=new Vector3[xy.Length];
            for(int i=0;i<xy.Length;i++)rest[i]=new Vector3(-xy[i].x,xy[i].y,-y[i].x);
            var ids=Enumerable.Range(0,rest.Length);
            hand=ids.Where(i=>xy[i].x>wrist+.016f).ToArray();
            pads=new Vector3[hand.Length];
            patch=ids.Where(i=>xy[i].x>.096f && xy[i].x<.22f && xy[i].y<hip+.045f && xy[i].y>hip-.255f).ToArray();
            var include=new bool[rest.Length];
            int n=patch.Length;
            x=new float[n];velocity=new float[n];indent=new float[n];lip=new float[n];depth=new float[n];
            basis=new Vector3[n];fade=new float[n];
            area=new float[rest.Length];areaNormal=new Vector3[rest.Length];
            for(int j=0;j<n;j++)
            {
                include[patch[j]]=true;
                fade[j]=Mathf.Clamp01((xy[patch[j]].x-.096f)/.017f);
            }
            var tri=source.triangles;
            var local=new List<int>();
            for(int i=0;i<tri.Length;i+=3)
            {
                int a=tri[i],b=tri[i+1],c=tri[i+2];
                if(!(include[a]||include[b]||include[c]))continue;
                var cross=Vector3.Cross(rest[b]-rest[a],rest[c]-rest[a]);
                float w=Mathf.Abs(Vector3.Dot(cross,normal))/6;
                area[a]+=w;area[b]+=w;area[c]+=w;
                local.Add(a);local.Add(b);local.Add(c);
            }
            triangles=local.ToArray();
        }
        public void Hide()
        {
            surface.enabled=false;
            body.enabled=true;
        }
        public void Dispose()
        {
            if(body)body.enabled=true;
            if(Application.isPlaying)UnityEngine.Object.Destroy(mesh);
            else UnityEngine.Object.DestroyImmediate(mesh);
        }
        static float Round(float a)
        {
            a=Mathf.Clamp01(a);
            return a*a*(3-2*a);
        }
        Vector3 Plane(Vector3 p)=>new Vector3(Vector3.Dot(p,normal),Vector3.Dot(p,tangent),p.y);

        public void Step(float dt,bool reset)
        {
            body.BakeMesh(mesh);
            mesh.GetVertices(points);
            mesh.GetNormals(normals);
            var world=body.localToWorldMatrix;
            var direction=world.inverse.MultiplyVector(normal);
            float outer=-1,top=-1,minPad=1,low=3;
            for(int j=0;j<patch.Length;j++)
            {
                var q=Plane(world.MultiplyPoint3x4(points[patch[j]]));
                outer=Mathf.Max(outer,q.x);
                top=Mathf.Max(top,q.z);
                basis[j]=q;
            }
            int padCount=0;
            foreach(int id in hand)
            {
                var pad=Plane(world.MultiplyPoint3x4(points[id]));
                if(pad.x>=outer+.042f || pad.z>=top+.047f)continue;
                minPad=Mathf.Min(minPad,pad.x);
                low=Mathf.Min(low,pad.z);
                pads[padCount++]=pad;
            }
            volume=returned=peak=crest=0;
            float support=0;
            load=-.1f;
            int deepest=0;
            for(int j=0;j<patch.Length;j++)
            {
                var q=basis[j];
                float h=-.1f;
                if(q.x>minPad-.042f && q.z>low-.061f)
                {
                    // Ignore samples whose best possible contact is already
                    // outside the lip, or hidden by a closer point on the glove.
                    for(int k=0;k<padCount;k++)
                    {
                        var pad=pads[k];
                        float dx=q.x-pad.x;
                        if(dx<-.042f || dx<=h) continue;
                        float dy=q.y-pad.y,dz=q.z-pad.z;
                        float value=dx-23*(dy*dy+dz*dz);
                        if(value>h)h=value;
                    }
                }
                if(h>load){load=h;deepest=j;}
                depth[j]=h;
                float d=h+.00062f,u=Mathf.Max(0,d+.003f);
                indent[j]=d>=.003f?d:u*u/.012f;
                lip[j]=fade[j]*Round(Mathf.Clamp01((-d-.001f)/.013f)*Mathf.Clamp01((d+.042f)/.024f));
                volume+=area[patch[j]]*indent[j];
                support+=area[patch[j]]*lip[j];
            }
            float amplitude=Mathf.Min(.006f,volume/Mathf.Max(1e-10f,support));
            float omega=2*Mathf.PI*profile.rate,drag=profile.damping*omega;
            float wd=Mathf.Sqrt(omega*omega-drag*drag),decay=Mathf.Exp(-drag*dt);
            float c=Mathf.Cos(wd*dt),s=Mathf.Sin(wd*dt)/wd;
            for(int j=0;j<patch.Length;j++)
            {
                int id=patch[j];
                float ring=amplitude*lip[j];
                returned+=ring*area[id];
                float goal=ring-indent[j];
                float u=x[j]-goal;
                x[j]=reset?goal:goal+decay*(u*(c+drag*s)+velocity[j]*s);
                velocity[j]=reset?0:decay*(velocity[j]*(c-drag*s)-u*(omega*omega*s));
                if(indent[j]>0 && x[j]>-indent[j])
                {
                    x[j]=-indent[j];velocity[j]=Mathf.Min(0,velocity[j]);
                }
                if(depth[j]>.001f && x[j]<-indent[j]-.00018f)
                {
                    x[j]=-indent[j]-.00018f;velocity[j]=Mathf.Max(0,velocity[j]);
                }
                peak=Mathf.Max(peak,-x[j]);
                crest=Mathf.Max(crest,x[j]);
                points[id]+=direction*x[j];
                compression[id]=new Vector2(Mathf.Clamp01(-x[j]/.013f),Mathf.Clamp01(x[j]/.005f));
                areaNormal[id]=Vector3.zero;
            }
            core=x[deepest];
            // Reorient just the displaced patch. Preserve all other custom
            // normals, including hard trim, skin transitions and atlas seams.
            for(int i=0;i<triangles.Length;i+=3)
            {
                int a=triangles[i],b=triangles[i+1],e=triangles[i+2];
                var n=Vector3.Cross(points[b]-points[a],points[e]-points[a]);
                areaNormal[a]+=n;areaNormal[b]+=n;areaNormal[e]+=n;
            }
            for(int j=0;j<patch.Length;j++)
            {
                int id=patch[j];
                var n=areaNormal[id];
                if(n.sqrMagnitude<1e-17f)continue;
                n*=1/Mathf.Sqrt(n.sqrMagnitude);
                if(Vector3.Dot(n,normals[id])<0)n=-n;
                normals[id]=Vector3.Lerp(normals[id],n,Round(Mathf.Abs(x[j])/.0015f)).normalized;
            }
            mesh.SetVertices(points);
            mesh.SetNormals(normals);
            mesh.SetUVs(4,compression);
            body.enabled=false;
            surface.enabled=true;
        }
    }
}
