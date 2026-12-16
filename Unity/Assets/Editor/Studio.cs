using System;
using System.IO;
using System.Linq;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEditor;
using UnityEditor.SceneManagement;
using Object=UnityEngine.Object;

namespace Meridian.Editor
{
    public static class Studio
    {
        public const string Output="Assets/Showcase/";
        public static readonly Vector4[] Eyes={
            new Vector4(.0344f,1.333f,.012f,.011f),
            new Vector4(.042f,1.532f,.0105f,.0105f),
            new Vector4(.0428f,1.499f,.012f,.0147f)
        };
        public static T Store<T>(T asset,string file) where T:Object
        {
            string path=Output+file;
            T previous=AssetDatabase.LoadAssetAtPath<T>(path);
            if(previous)
            {
                EditorUtility.CopySerialized(asset,previous);
                EditorUtility.SetDirty(previous);
                Object.DestroyImmediate(asset);
                return previous;
            }
            AssetDatabase.CreateAsset(asset,path);
            return asset;
        }
        public static LightRig[] Setup()
        {
            if(!AssetDatabase.IsValidFolder("Assets/Showcase")) AssetDatabase.CreateFolder("Assets","Showcase");
            var pipeline=ScriptableObject.CreateInstance<MeridianPipeline>();
            foreach(string pass in new[]{"Sky","Atmosphere"})
            {
                var shader=Shader.Find("Meridian/"+pass);
                if(!shader) continue;
                var m=Store(new Material(shader){name=pass},pass+".mat");
                if(pass=="Sky") pipeline.sky=m;
                else pipeline.atmosphere=m;
            }
            pipeline.name="Meridian";
            GraphicsSettings.defaultRenderPipeline=Store(pipeline,"Meridian.asset");
            QualitySettings.renderPipeline=null;
            QualitySettings.skinWeights=SkinWeights.FourBones;
            QualitySettings.antiAliasing=4;
            var lights=Enum.GetValues(typeof(Weather)).Cast<Weather>().Select(w=>
            {
                var l=ScriptableObject.CreateInstance<LightRig>();
                l.name=w.ToString();
                l.Preset(w);
                return Store(l,w+".asset");
            }).ToArray();
            Shader.SetGlobalVector("_HeadRight",Vector3.left);
            Shader.SetGlobalVector("_HeadForward",Vector3.forward);
            return lights;
        }
        public static Material Surface(string name,string key,int model)
        {
            var m=new Material(Shader.Find("Meridian/Character")){name=name+"_"+key};
            var paint=Proof.Texture(name,key);
            if(paint) m.mainTexture=paint;
            void Set(string prop,float value)=>m.SetFloat("_"+prop,value);
            void Tex(string prop,string suffix)
            {
                var t=Proof.Texture(name,suffix);
                if(t) m.SetTexture("_"+prop,t);
            }
            Set("Model",model);
            m.SetVector("_Eye",Eyes[model]);
            Tex("Mask",key+"_DataMask");
            int kind=key switch{
                "Face"=>1, "Hair"=>2, "Iris_Left"=>3, "Sclera"=>4,
                "Lips"=>9, "Lashes" or "Tongue" or "Cavity"=>10, "Skin"=>11, _=>0 };
            Set("Kind",kind);
            if(kind==1 || kind==9)
            {
                Tex("FaceSDF","Face_DataSDF"); Set("Edge",0);
                Set("Cull",2);
                Set("Spec",0);
            }
            if(kind==2)
            {
                Tex("Flow","Hair_DataFlow");
                Set("Edge",.19f); Set("Spec",.033f); Set("Chroma",.94f); Set("Width",.027f);
                m.SetColor("_Ink",model==2?new Color(.31f,.071f,.1f):model==1?new Color(.39f,.24f,.18f):new Color(.12f,.1f,.24f));
            }
            if(kind==3||kind==4||kind==10) {Set("Edge",0);Set("Spec",0);}
            if(kind==11) {Set("Edge",0);Set("Spec",.018f);Set("Roughness",.69f);}
            if(kind==1||kind==9||kind==11)Set("Skin",1);
            if(model==1 && (key=="Arms"||key=="Legs"||key=="Torso"))Set("Skin",.97f);
            Set("Warmth",model==1?.41f:.61f);
            if(key=="Lashes")m.SetColor("_Tint",new Color(.39f,.137f,.16f));
            if(key=="Tongue")m.SetColor("_Tint",new Color(.94f,.4f,.48f));
            if(key=="Cavity")m.SetColor("_Tint",new Color(.37f,.058f,.098f));
            if(key=="Horns" || key=="Boots")
            {
                Set("Metal",.48f);Set("Spec",.26f);Set("Roughness",.35f);
            }
            // Paint masks distinguish skin, hardware and fabric within shared atlases.
            if(key==new[]{"Upper_Body","Torso","Cape"}[model])Set("Clasp",1);
            if(kind==0 && key!="Horns" && key!="Tail")
            {
                bool drape=key=="Cape" || key=="Accessories" || key=="Outfit";
                Set("Satin",drape?.52f:.39f);
                Set("Film",drape?.65f:.3f);
                Set("Edge",drape?.105f:.145f);
                Set("Roughness",drape?.57f:.39f);
                Set("Spec",drape?.11f:.19f);
                if(model==0 && !drape)Set("Metal",.49f);
            }
            return Store(m,m.name+".mat");
        }
        public static GameObject Character(int model)
        {
            string name=Proof.Names[model];
            var go=Proof.Load(name,false);
            var mats=new System.Collections.Generic.Dictionary<string,Material>();
            foreach(var r in go.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                var ms=r.sharedMaterials;
                for(int j=0;j<ms.Length;j++)
                {
                    string key=ms[j].name;
                    if(!mats.ContainsKey(key))mats[key]=Surface(name,key,model);
                    ms[j]=mats[key];
                }
                r.sharedMaterials=ms;
            }
            return go;
        }
        public static void Test()
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
            var lights=Setup();
            var camera=Proof.CreateCamera();
            camera.orthographic=true;
            lights[0].Apply(0);
            for(int k=0;k<3;k++)
            {
                var go=Character(k);
                camera.transform.rotation=Quaternion.Euler(0,180,0);
                camera.transform.position=new Vector3(0,Eyes[k].y,3);
                camera.orthographicSize=.2f;
                Proof.Save(camera,go.name+"/check",1000,1000);
                camera.orthographicSize=.92f;
                camera.transform.position=new Vector3(0,.86f,3);
                Proof.Save(camera,go.name+"/rest",1200,1200);
                Object.DestroyImmediate(go);
            }
            AssetDatabase.SaveAssets();
        }
    }
}
