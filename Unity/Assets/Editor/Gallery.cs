using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Object=UnityEngine.Object;

namespace Meridian.Editor
{
    public static class Gallery
    {
        public static Stage Build(int model,LightRig[] lights)
        {
            var root=new GameObject("Meridian Stage");
            var s=root.AddComponent<Stage>();
            s.lens=Proof.CreateCamera();
            s.lens.transform.SetParent(root.transform);
            s.lights=lights;
            var go=Studio.Character(model);
            go.transform.SetParent(root.transform);
            s.actor=go.AddComponent<Performer>();
            s.actor.model=model;
            s.actor.Prepare();
            s.Sample(0,0);
            return s;
        }
        public static void Shot(Stage s,string key,Weather weather,Framing frame,Gesture pose=Gesture.Portrait,
             Expression face=Expression.Smile,float time=1.4f,int w=1280,int h=720,float yaw=0)
        {
            s.framing=frame;s.weather=weather;s.gesture=pose;s.expression=face;
            s.Sample(time,0);
            for(int j=1;j<=8;j++)s.Sample(time+j/60f,1f/60);
            s.Compose(yaw);
            Capture(s,key,w,h);
        }
        static void Capture(Stage s,string key,int w,int h)
        {
            // Several Camera.Render calls can occur within one Editor frame.
            // Snapshot the evaluated skin after every pose to avoid stale GPU buffers.
            var frozen=new System.Collections.Generic.List<GameObject>();
            var skins=s.actor.GetComponentsInChildren<SkinnedMeshRenderer>().Where(r=>r.enabled).ToArray();
            foreach(var r in skins)
            {
                var mesh=new Mesh();
                r.BakeMesh(mesh);
                var proxy=new GameObject("Evaluated",typeof(MeshFilter),typeof(MeshRenderer));
                proxy.transform.SetParent(r.transform,false);
                proxy.GetComponent<MeshFilter>().sharedMesh=mesh;
                proxy.GetComponent<MeshRenderer>().sharedMaterials=r.sharedMaterials;
                r.enabled=false;
                frozen.Add(proxy);
            }
            try {Proof.Save(s.lens,s.actor.name+"/"+key,w,h);}
            finally
            {
                foreach(var proxy in frozen)
                {
                    Object.DestroyImmediate(proxy.GetComponent<MeshFilter>().sharedMesh);
                    Object.DestroyImmediate(proxy);
                }
                foreach(var r in skins) r.enabled=true;
            }
        }
        // The short motion cycle is sampled continuously, without resetting the integrator.
        static void Motion(Stage s)
        {
            s.framing=Framing.Motion;
            s.gesture=Gesture.Dance;
            s.weather=Weather.Horizon;
            s.expression=Expression.Smile;
            s.Sample(-1,0);
            for(int j=-59;j<=0;j++) s.Sample(j/60f,1f/60);
            for(int f=0;f<48;f++)
            {
                for(int k=1;k<=4;k++)
                {
                    float t=f/15f+k/60f;
                    s.Sample(t,1f/60f,Mathf.Clamp01(1-Mathf.Abs(t-1.6f)*9));
                }
                s.Compose(-9+14*Mathf.Sin(f*Mathf.PI/24));
                Capture(s,"sequence/"+f.ToString("D3"),800,624);
            }
        }
        // Change one light contribution per column while keeping camera, rig
        // state and time fixed. Never modify a serialized preset for a comparison.
        static void CaptureLighting(Stage s)
        {
            var shared=s.lights;
            s.lights=shared.ToArray();
            var test=Object.Instantiate(shared[(int)Weather.Studio]);
            s.lights[(int)Weather.Studio]=test;
            test.key=new Color(.78f,.79f,.91f);
            test.direction=new Vector3(.86f,.14f,-.47f);
            test.shadow=new Color(.31f,.25f,.4f);
            test.rimPower=test.fillPower=test.fogPower=0;
            void Column(string label)=>Shot(s,label,Weather.Studio,Framing.Beauty,w:624,h:704);
            Column("keyOnly");
            test.rimPower=1.6f; test.rimWidth=.54f; test.rim=new Color(.19f,.93f,1);
            Column("plusRim");
            test.rimPower=0; test.fillPower=.66f; test.softness=.48f;
            test.fill=new Color(1,.65f,.52f);
            Column("plusFill");
            test.fillPower=0;test.softness=.13f;
            test.fogCentre=new Vector3(-.21f,s.actor.EyeHeight-.25f,.12f);
            test.fogRadius=.78f;test.fog=new Color(.67f,.72f,1);test.fogPower=.95f;
            Column("plusFog");
            s.lights=shared;
            Object.DestroyImmediate(test);
        }
        static void Details(Stage s)
        {
            var weather=new[]{Weather.Rain,Weather.Sky,Weather.Sunset}[s.actor.model];
            for(int j=0;j<32;j++)
            {
                float t=j/16f;
                float sweep=Mathf.Sin(t*Mathf.PI);
                string id=j.ToString("D3");
                Shot(s,"fire/"+id,Weather.Horizon,Framing.Gem,Gesture.Rest,Expression.Neutral,
                    time:t,w:480,h:360,yaw:-12+27*sweep);
            }
            s.gesture=Gesture.Portrait;
            s.framing=Framing.Beauty;
            s.weather=weather;
            s.expression=Expression.Smile;
            s.Sample(0,0);
            for(int j=0;j<32;j++)
            {
                float t=j/16f;
                for(int k=0;k<4;k++)s.Sample(t+k/64f,1/64f);
                s.Compose(10*Mathf.Sin(t*Mathf.PI));
                Capture(s,"weather/"+j.ToString("D3"),416,448);
            }
        }
        static void CaptureHairFlow(Stage s)
        {
            void CaptureHair(string key)=>Shot(s,key,Weather.Studio,Framing.Hair,Gesture.Dance,
                Expression.Neutral,time:.65f,w:948,h:716,yaw:-30);
            Shader.SetGlobalFloat("_FlowReview",1);
            try { CaptureHair("strand"); }
            finally { Shader.SetGlobalFloat("_FlowReview",0); }
            CaptureHair("strandLit");
        }
        [MenuItem("Meridian/Capture final gallery")]
        public static void Final()
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
            var lighting=Studio.Setup();
            for(int k=0;k<3;k++)
            {
                var s=Build(k,lighting);
                CaptureHairFlow(s);
                Shot(s,"orbital",Weather.Orbit,Framing.Orbital,Gesture.Reach,w:2560,h:1440);
                Shot(s,"parity",Weather.Orbit,Framing.Orbital,Gesture.Reach,w:1920,h:1080);
                Shot(s,"beauty",Weather.Horizon,Framing.Beauty,w:1260,h:1416);
                Shot(s,"full",Weather.Studio,Framing.Full,w:1320,h:1440);
                Shot(s,"rearMotion",Weather.Horizon,Framing.Motion,Gesture.Dance,w:1060,h:1040,yaw:152);
                Shot(s,"quarter",Weather.Studio,Framing.Full,w:990,h:1080,yaw:42);
                Shot(s,"back",Weather.Studio,Framing.Full,w:990,h:1080,yaw:171);
                Shot(s,"side",Weather.Studio,Framing.Full,w:990,h:1080,yaw:84);
                s.framing=Framing.Contact; s.gesture=Gesture.Rest; s.weather=Weather.Studio;
                s.expression=Expression.Neutral;
                s.Sample(0,0);
                s.lens.transform.position=new Vector3(0,s.actor.Bone("eye.L").position.y,3);
                s.lens.orthographicSize=.125f;
                Capture(s,"comparison",1000,1000);
                s.lens.transform.position=new Vector3(0,.86f,3);
                s.lens.orthographicSize=.92f;
                Capture(s,"sourceFit",1400,1400);
                s.gazeX=.9f;
                Shot(s,"exGaze",Weather.Studio,Framing.Contact,Gesture.Rest,Expression.Neutral,w:512,h:480);
                s.gazeX=0;
                Shot(s,"fabric",Weather.Horizon,Framing.Fabric,Gesture.Portrait,w:1216,h:1344);
                foreach(var f in new[]{Framing.Eyes,Framing.Gem,Framing.Hair})
                    Shot(s,"detail"+f,Weather.Horizon,f,f==Framing.Hair?Gesture.Portrait:Gesture.Rest,Expression.Neutral,w:1232,h:820);
                foreach(var g in new[]{Gesture.Open,Gesture.Point,Gesture.Fist,Gesture.Reach})
                    Shot(s,"hand"+g,Weather.Studio,Framing.Hand,g,w:800,h:800,yaw:g==Gesture.Reach?26:0);
                foreach(Expression e in Enum.GetValues(typeof(Expression)))
                    Shot(s,"ex"+e,Weather.Studio,Framing.Contact,Gesture.Rest,e,w:512,h:480);
                foreach(Weather w in new[]{Weather.Studio,Weather.Rain,Weather.Sky,Weather.Sunset})
                    Shot(s,"sky"+w,w,Framing.Beauty,w:1104,h:864);
                Contours(s);
                Shot(s,"arms",Weather.Studio,Framing.Fabric,Gesture.Crouch,w:1272,h:1080,yaw:26);
                Shot(s,"balance",Weather.Studio,Framing.Fabric,Gesture.Settle,time:.565f,w:1272,h:1080,yaw:-47);
                Motion(s);
                CaptureLighting(s);
                Details(s);
                CaptureHands(s);
                Object.DestroyImmediate(s.gameObject);
            }
            AssetDatabase.SaveAssets();
        }
        static void CaptureHands(Stage s)
        {
            s.weather=Weather.Studio;
            s.expression=Expression.Neutral;
            s.framing=Framing.Hand;
            s.gesture=Gesture.Rest;
            s.Sample(0,0);
            var hand=s.actor.Bone("hand.L");
            var palm=Quaternion.Inverse(hand.rotation)*Vector3.down;
            foreach(var g in new[]{Gesture.Open,Gesture.Fist,Gesture.Point,Gesture.Reach})
            {
                s.gesture=g;
                s.Sample(1.4f,0);
                if(g==Gesture.Reach)for(int j=1;j<=8;j++)s.Sample(1.4f+j/60f,1f/60);
                var pivot=s.actor.Bone("middle_proximal.L").position;
                var axis=(pivot-hand.position).normalized;
                var normal=hand.rotation*palm;
                var eye=normal+.12f*axis-.115f*Vector3.Cross(normal,axis);
                s.lens.fieldOfView=43;
                s.lens.transform.position=pivot+eye.normalized*.285f;
                s.lens.transform.LookAt(pivot,axis);
                Capture(s,"palm"+g,720,720);
            }
            var right=s.actor.Bone("middle_proximal.R").position;
            s.lens.transform.position=right+new Vector3(.24f,.03f,.23f);
            s.lens.transform.LookAt(right);
            Capture(s,"contact",720,720);
        }
        public static void Fittings()
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
            var lighting=Studio.Setup();
            for(int k=0;k<3;k++)
            {
                var s=Build(k,lighting);
                CaptureHairFlow(s);
                Shot(s,"fitted",Weather.Studio,Framing.Full,w:990,h:1080);
                Shot(s,"back",Weather.Studio,Framing.Full,w:990,h:1080,yaw:171);
                Shot(s,"side",Weather.Studio,Framing.Full,w:990,h:1080,yaw:84);
                Shot(s,"stress",Weather.Studio,Framing.Full,Gesture.Crouch,w:990,h:1080,yaw:40);
                Shot(s,"layers",Weather.Horizon,Framing.Fabric,w:990,h:1080);
                Shot(s,"skew",Weather.Studio,Framing.Fabric,Gesture.Dance,w:990,h:1080,yaw:37);
                Shot(s,"shoulder",Weather.Studio,Framing.Fabric,Gesture.Portrait,w:990,h:1080,yaw:143);
                Shot(s,"rear",Weather.Horizon,Framing.Motion,Gesture.Dance,w:990,h:1080,yaw:152);
                foreach(var e in new[]{Expression.Neutral,Expression.Blink,Expression.Wink,Expression.Happy,Expression.Shy,Expression.Surprised})
                    Shot(s,"ex"+e,Weather.Studio,Framing.Contact,Gesture.Rest,e,w:512,h:480);
                Shot(s,"skin",Weather.Horizon,Framing.Beauty,w:990,h:1080);
                Shot(s,"clasp",Weather.Horizon,Framing.Gem,Gesture.Rest,Expression.Neutral,w:912,h:608);
                Shot(s,"locks",Weather.Horizon,Framing.Hair,w:912,h:608);
                Shot(s,"eye",Weather.Horizon,Framing.Eyes,Gesture.Rest,Expression.Neutral,w:912,h:608);
                Shot(s,"option",Weather.Orbit,Framing.Orbital,Gesture.Reach);
                CaptureHands(s);
                Object.DestroyImmediate(s.gameObject);
            }
            AssetDatabase.SaveAssets();
        }
        static void Contours(Stage s)
        {
            Shot(s,"crouchSide",Weather.Studio,Framing.Full,Gesture.Crouch,w:1040,h:1152,yaw:85);
            Shot(s,"crouchFront",Weather.Studio,Framing.Full,Gesture.Crouch,w:1040,h:1152);
            Shot(s,"crouch",Weather.Studio,Framing.Full,Gesture.Crouch,w:1040,h:1152,yaw:40);
            Shot(s,"handLoose",Weather.Studio,Framing.Hand,Gesture.Crouch,w:820,h:820,yaw:-18);
            Shot(s,"palmLoose",Weather.Studio,Framing.Hand,Gesture.Crouch,w:820,h:820,yaw:41);
            s.framing=Framing.Full;
            s.Compose(90);
            s.lens.orthographic=true;
            s.lens.orthographicSize=.228f;
            var pivot=s.actor.Bone("upper_leg.R").position;
            s.lens.transform.position=pivot+new Vector3(3,-.054f,.028f);
            Capture(s,"flex",912,824);
            Shot(s,"lift",Weather.Studio,Framing.Full,Gesture.Lift,w:1024,h:1080,yaw:70);
        }
        public static void CheckContours()
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
            var lighting=Studio.Setup();
            for(int k=0;k<3;k++)
            {
                var s=Build(k,lighting);
                Contours(s);
                string dir=Proof.Work+s.actor.name+"/";
                SurfaceSamples.CapturePoses(s,dir+"poses.bin");
                using var samples=new SurfaceSamples(s.actor,dir+"touch.bin");
                using var trace=new StreamWriter(dir+"pressure.csv");
                s.gesture=Gesture.Touch;s.framing=Framing.Pressure;
                for(int i=0;i<72;i++)
                {
                    s.Sample(i/30f,1/30f);
                    samples.Capture();
                    trace.WriteLine(s.actor.contact.Metrics);
                    if(i==0||i==16||i==42||i==49)Capture(s,"press"+i,688,734);
                }
                Object.DestroyImmediate(s.gameObject);
            }
        }
        public static void CheckMotion()
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
            var lighting=Studio.Setup();
            for(int k=0;k<3;k++)
            {
                var s=Build(k,lighting);
                s.gesture=Gesture.Dance;
                s.Sample(0,0);
                for(int j=0;j<450;j++)s.Sample(j/60f,1/60f);
                var p=s.actor.springs;
                Debug.Log($"PLAYBACK {s.actor.name} {p.WorstContact} {p.PeakResidualMM} mm");
                SurfaceSamples.CapturePoses(s,Proof.Work+s.actor.name+"/poses.bin");
                foreach(var action in new[]{Gesture.Dance,Gesture.Settle})
                {
                    s.gesture=action;
                    s.framing=Framing.Motion;
                    s.weather=Weather.Studio;
                    s.Sample(-1,0);
                    for(int j=-59;j<=0;j++)s.Sample(j/60f,1/60f);
                    string key=action==Gesture.Dance?"motion":"settle";
                    using var samples=new SurfaceSamples(s.actor,Proof.Work+s.actor.name+"/"+key+".bin");
                    int stride=action==Gesture.Dance?4:2;
                    for(int j=0;j<192/stride;j++)
                    {
                        for(int t=1;t<=stride;t++)s.Sample((j*stride+t)/60f,1/60f);
                        samples.Capture();
                        if(j%4==0)
                        {
                            s.Compose(action==Gesture.Dance?-70:23);
                            Capture(s,key+j,792,792);
                        }
                    }
                    Debug.Log($"PLAYBACK {s.actor.name} {action} tissue {p.Tissue.PeakMM} tip {p.PeakResidualMM} mm");
                }
                Object.DestroyImmediate(s.gameObject);
            }
        }
        public static void TestHands()
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
            var lighting=Studio.Setup();
            for(int k=0;k<3;k++)
            {
                var s=Build(k,lighting);
                CaptureHands(s);
                Shot(s,"closed",Weather.Studio,Framing.Hand,Gesture.Fist,w:640,h:640);
                Shot(s,"sideFist",Weather.Studio,Framing.Hand,Gesture.Fist,w:640,h:640,yaw:95);
                Object.DestroyImmediate(s.gameObject);
            }
        }
    }
}
