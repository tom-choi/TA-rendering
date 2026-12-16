using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEditor.SceneManagement;
using Object = UnityEngine.Object;

namespace Meridian.Editor
{
    public static class Proof
    {
        public static readonly string[] Names={"Vesper","Aurelia","Rowan"};
        public static string Work => Path.GetFullPath(Application.dataPath+"/../../.local-ref/work/");
        public static string Local(string name) => "Assets/Local/"+name+"/";
        public static Texture2D Texture(string name,string key) =>
            AssetDatabase.LoadAssetAtPath<Texture2D>(Local(name)+key+".jpg") ??
            AssetDatabase.LoadAssetAtPath<Texture2D>(Local(name)+key+".png");

        public static GameObject Load(string name,bool source)
        {
            var path=Local(name)+name+(source?"Source":"")+".fbx";
            var model=AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if(!model) throw new Exception("Run Blender export first: "+path);
            var go=Object.Instantiate(model);
            go.name=name;
            var anim=go.GetComponent<Animator>();
            Debug.Log($"CHECK {name} avatar={anim?.avatar?.isValid} human={anim?.isHuman}");
            if(anim) anim.enabled=false;
            var rig=go.GetComponentsInChildren<Transform>().ToDictionary(t=>t.name);
            foreach(var joint in new[]{"head","eye.L","hand.L","upper_arm.R"})
                Debug.Log($"BONE {joint} {rig[joint].position:F5}");
            foreach(var r in go.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                r.updateWhenOffscreen=true;
                for(int i=0;i<r.sharedMesh.blendShapeCount;i++) r.SetBlendShapeWeight(i,0);
                var ms=r.sharedMaterials;
                Debug.Log($"MESH {r.name} {string.Join(",",ms.Select(x=>x.name))} {r.sharedMesh.blendShapeCount}");
                for(int i=0;i<ms.Length;i++)
                {
                    string key=ms[i].name.Replace(name+"_","");
                    var tex=Texture(name,key);
                    var mat=new Material(Shader.Find("Unlit/Texture")) {name=key, mainTexture=tex};
                    if(tex==null)
                    {
                        mat=new Material(Shader.Find("Unlit/Color")){name=key};
                        mat.color=key=="Sclera"? Color.white : key=="Tongue"? new Color(.9f,.37f,.45f):new Color(.16f,.04f,.09f);
                    }
                    ms[i]=mat;
                }
                r.sharedMaterials=ms;
            }
            return go;
        }

        public static Camera CreateCamera()
        {
            var cam=new GameObject("Camera",typeof(Camera)).GetComponent<Camera>();
            cam.enabled=false;
            cam.clearFlags=CameraClearFlags.SolidColor;
            cam.backgroundColor=new Color(.29f,.32f,.42f);
            cam.nearClipPlane=.01f; cam.farClipPlane=50;
            return cam;
        }
        public static void Save(Camera camera,string file,int width,int height,int aa=4)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Work+file));
            var previous=RenderTexture.active;
            var target=RenderTexture.GetTemporary(width,height,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.Default,aa);
            camera.targetTexture=target;
            camera.aspect=width/(float)height;
            camera.Render();
            RenderTexture.active=target;
            var result=new Texture2D(width,height,TextureFormat.RGB24,false);
            result.ReadPixels(new Rect(0,0,width,height),0,0);
            result.Apply();
            File.WriteAllBytes(Work+file+".png",result.EncodeToPNG());
            Object.DestroyImmediate(result);
            camera.targetTexture=null;
            RenderTexture.active=previous;
            RenderTexture.ReleaseTemporary(target);
            Debug.Log("SAVED "+file);
        }
        public static void Baseline()
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
            var saved=UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline;
            UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline=null;
            var cam=CreateCamera();
            cam.orthographic=true;
            foreach(string name in Names)
            {
                var go=Load(name,true);
                var rig=go.GetComponentsInChildren<Transform>().ToDictionary(t=>t.name);
                float eye=rig["eye.L"].position.y;
                void Shot(string key,float y,float h,int size)
                {
                    cam.transform.position=new Vector3(0,y,3);
                    cam.transform.rotation=Quaternion.Euler(0,180,0);
                    cam.orthographicSize=h*.5f;
                    Save(cam,name+"/"+key,size,size);
                }
                Shot("source",.86f,1.84f,1400);
                Shot("face",eye,.25f,1000);
                Shot("chest",rig["upper_arm.L"].position.y-.03f,.35f,700);
                Object.DestroyImmediate(go);
            }
            UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline=saved;
        }
    }
}
