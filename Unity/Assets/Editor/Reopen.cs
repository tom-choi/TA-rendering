using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Meridian.Editor
{
    // Run separately from generation so a broken serialized reference cannot
    // be silently repaired by the material factory during the check.
    public static class Reopen
    {
        public static void Check()
        {
            Directory.CreateDirectory(Proof.Work);
            File.WriteAllText(Proof.Work+"unity.csv",Publish.Columns);
            foreach(string name in Proof.Names)
            {
                var scene=EditorSceneManager.OpenScene(Studio.Output+name+".unity");
                var stage=scene.GetRootGameObjects().Select(x=>x.GetComponent<Stage>()).First(x=>x);
                if(!stage.actor || !stage.lens || stage.lights.Any(l=>!l))throw new Exception("Incomplete scene "+name);
                foreach(var r in stage.actor.GetComponentsInChildren<SkinnedMeshRenderer>(true))
                {
                    if(!r.sharedMesh) throw new Exception("Unresolved mesh "+r.name);
                    foreach(var mat in r.sharedMaterials)
                    {
                        if(!mat || !mat.shader || !mat.shader.isSupported) throw new Exception("Broken material "+r.name);
                        string key=mat.name.Substring(name.Length+1);
                        void Match(string prop,string file,bool required=false)
                        {
                            var expected=Proof.Texture(name,file);
                            if((!expected && required) || expected!=mat.GetTexture(prop))
                                throw new Exception($"Missing or incorrect {file} on {mat.name}/{prop}");
                        }
                        Match("_MainTex",key);
                        Match("_Mask",key+"_DataMask");
                        if(key=="Hair") Match("_Flow","Hair_DataFlow",true);
                        if(key=="Face" || key=="Lips") Match("_FaceSDF","Face_DataSDF",true);
                    }
                }
                stage.actor.Prepare();
                Publish.Validate(stage.actor);
                stage.Sample(1.4f,0);
                for(int j=1;j<=8;j++) stage.Sample(1.4f+j/60f,1f/60);
                Proof.Save(stage.lens,"reloaded/"+name,1920,1080);
            }
        }
    }
}
