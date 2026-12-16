using System;
using System.IO;
using System.Linq;
using UnityEngine;

namespace Meridian
{
    // Raw evaluated surfaces for independent BVH checks. Only used by the QA probe.
    public sealed class SurfaceSamples : IDisposable
    {
        readonly BinaryWriter stream;
        readonly Performer actor;
        readonly StreamWriter response;
        int frame;
        readonly SkinnedMeshRenderer[] skins;
        readonly Mesh snapshot=new Mesh();

        public SurfaceSamples(Performer actor,string file)
        {
            this.actor=actor;
            stream=new BinaryWriter(File.Create(file));
            response=new StreamWriter(Path.ChangeExtension(file,".csv"));
            response.WriteLine("frame,part,x,y,z,height");
            skins=actor.GetComponentsInChildren<SkinnedMeshRenderer>()
                .Where(r=>r.name=="Body" || r.name=="Hair" || r.name.StartsWith("Spring_")).ToArray();
            stream.Write(skins.Length);
            foreach(var r in skins)
            {
                var m=r.sharedMesh;
                var indices=m.triangles;
                var springs=r.bones.Select(b=>b.name.StartsWith("Spring_")).ToArray();
                var weights=m.boneWeights;
                stream.Write(r.name);
                stream.Write(m.vertexCount);
                stream.Write(indices.Length);
                if(r.name=="Body")
                {
                    var bind=m.uv2;
                    var depth=m.uv3;
                    for(int j=0;j<m.vertexCount;j++)
                    {
                        stream.Write(bind[j].x);
                        stream.Write(depth[j].x);
                        stream.Write(bind[j].y);
                    }
                }
                foreach(int j in indices)stream.Write(j);
                foreach(var w in weights)
                    stream.Write((springs[w.boneIndex0]?w.weight0:0)+(springs[w.boneIndex1]?w.weight1:0)+
                                 (springs[w.boneIndex2]?w.weight2:0)+(springs[w.boneIndex3]?w.weight3:0));
            }
        }
        // The glove and torso share a mesh. UV1.x retains the lateral bind
        // coordinate, which still separates them after the elbow bends.
        public void CaptureReach(string path)
        {
            using var file=new BinaryWriter(File.Create(path));
            foreach(var r in skins)
            {
                if(r.name!="Body" && !r.name.Contains("chest_bow") && !r.name.Contains("cape"))continue;
                r.BakeMesh(snapshot);
                var xyz=snapshot.vertices;
                var bind=snapshot.uv2;
                var indices=snapshot.triangles;
                file.Write(r.name);
                file.Write(xyz.Length);
                file.Write(indices.Length);
                for(int j=0;j<xyz.Length;j++)
                {
                    var p=r.transform.TransformPoint(xyz[j]);
                    file.Write(p.x);file.Write(p.y);file.Write(p.z);
                    file.Write(bind[j].x);
                }
                foreach(int id in indices)file.Write(id);
            }
        }

        public static void CapturePoses(Stage stage,string file)
        {
            using var samples=new SurfaceSamples(stage.actor,file);
            foreach(Gesture gesture in Enum.GetValues(typeof(Gesture)))
            {
                if(gesture==Gesture.Touch)continue; // Recorded separately at 30 Hz.
                stage.gesture=gesture;
                stage.Sample(1.4f,0);
                for(int j=1;j<=8;j++)stage.Sample(1.4f+j/60f,1/60f);
                samples.Capture();
            }
        }
        public void Capture()
        {
            actor.springs.Tissue.Record(response,frame++);
            foreach(var r in skins)
            {
                Mesh skin=r.name=="Body"?actor.contact?.Current:null;
                if(!skin){r.BakeMesh(snapshot);skin=snapshot;}
                var transform=r.localToWorldMatrix;
                foreach(var vertex in skin.vertices)
                {
                    var p=transform.MultiplyPoint3x4(vertex);
                    stream.Write(p.x);stream.Write(p.y);stream.Write(p.z);
                }
            }
        }
        public void Dispose()
        {
            stream.Dispose();
            response.Dispose();
            if(Application.isPlaying)UnityEngine.Object.Destroy(snapshot);
            else UnityEngine.Object.DestroyImmediate(snapshot);
        }
    }
}
