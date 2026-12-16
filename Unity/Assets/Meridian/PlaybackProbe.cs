using System;
using System.Collections;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace Meridian
{
    /// Only active in a standalone build launched with -meridianProbe <output directory>.
    public sealed class PlaybackProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void StartTest()
        {
            var args=Environment.GetCommandLineArgs();
            int index=Array.IndexOf(args,"-meridianProbe");
            if(index<0 || index+1>=args.Length || Application.isEditor) return;
            var go=new GameObject("Player measurement");
            DontDestroyOnLoad(go);
            var probe=go.AddComponent<PlaybackProbe>();
            probe.StartCoroutine(probe.Measure(args[index+1]));
        }
        IEnumerator Measure(string path)
        {
            Directory.CreateDirectory(path);
            QualitySettings.vSyncCount=0;
            Application.targetFrameRate=-1;
            Application.runInBackground=true;
            string file=Path.Combine(path,"player.csv");
            File.WriteAllText(file,"model,device,width,height,frames,fps,p50ms,p95ms,springLinks,peakAngle,stretchMetres,capsules,projections,maxResidualMM\n");
            for(int i=0;i<SceneManager.sceneCountInBuildSettings;i++)
            {
                if(i>0) yield return SceneManager.LoadSceneAsync(i);
                var stage=FindFirstObjectByType<Stage>();
                stage.cycle=false;
                stage.play=false;
                stage.lens.enabled=false;
                stage.gesture=Gesture.Dance;
                stage.weather=Weather.Horizon;
                stage.framing=Framing.Motion;
                var rt=new RenderTexture(1920,1080,24,RenderTextureFormat.ARGB32){antiAliasing=4};
                rt.Create();
                stage.lens.targetTexture=rt;
                stage.lens.aspect=16/9f;
                // Batch players skip the automatic camera loop. Force every sample
                // through the SRP and synchronize with a one-pixel GPU read.
                var witness=new Texture2D(1,1,TextureFormat.RGB24,false);
                void Frame(int j)
                {
                    stage.Sample(j/60f,1f/60);
                    stage.lens.Render();
                    var old=RenderTexture.active;
                    RenderTexture.active=rt;
                    witness.ReadPixels(new Rect(960,540,1,1),0,0,false);
                    RenderTexture.active=old;
                }
                for(int j=0;j<90;j++) {Frame(j);yield return null;}
                if(witness.GetPixel(0,0).maxColorComponent<.005f)
                {
                    Debug.LogError("Empty player image");
                    Application.Quit(2);
                    yield break;
                }
                double[] intervals=new double[360];
                double prev=Time.realtimeSinceStartupAsDouble;
                for(int j=0;j<intervals.Length;j++)
                {
                    Frame(j+90);
                    yield return null;
                    double now=Time.realtimeSinceStartupAsDouble;
                    intervals[j]=1000*(now-prev);
                    prev=now;
                }
                Array.Sort(intervals);
                var physics=stage.actor.springs;
                string line=string.Format(CultureInfo.InvariantCulture,
                    "{0},{1},1920,1080,{2},{3:F1},{4:F3},{5:F3},{6},{7:F3},{8:G5},{9},{10},{11:G5}\n",
                    stage.actor.name,SystemInfo.graphicsDeviceName,intervals.Length,1000/intervals.Average(),
                    intervals[180],intervals[342],physics.Count,physics.PeakDegrees,physics.PeakStretch,
                    physics.CapsuleCount,physics.Projections,physics.PeakResidualMM);
                Debug.Log(line);
                if(physics.PeakResidualMM>.01f)Debug.LogError("Contact at "+physics.WorstContact);
                File.AppendAllText(file,line);
                stage.gesture=Gesture.Reach;stage.weather=Weather.Orbit;stage.framing=Framing.Orbital;
                stage.play=false;
                stage.Sample(1.4f,0);
                for(int j=1;j<=8;j++) stage.Sample(1.4f+j/60f,1f/60);
                for(int j=0;j<4;j++) {stage.lens.Render();yield return null;}
                Destroy(witness);
                var tex=new Texture2D(1920,1080,TextureFormat.RGB24,false);
                string folder=Path.Combine(path,stage.actor.name);
                Directory.CreateDirectory(folder);
                void Save(string dst,bool lossless=false)
                {
                    var prevRT=RenderTexture.active;
                    RenderTexture.active=rt;
                    tex.ReadPixels(new Rect(0,0,1920,1080),0,0,false);
                    RenderTexture.active=prevRT;
                    File.WriteAllBytes(dst,lossless?tex.EncodeToPNG():tex.EncodeToJPG(97));
                }
                Save(folder+".png",true);
                using var samples=new SurfaceSamples(stage.actor,Path.Combine(folder,"motion.bin"));
                samples.CaptureReach(Path.Combine(folder,"grip.bin"));

                // Outside the timing window. Inspect the actual player skinning
                // path across the full orbit, including the underside of each cape.
                foreach(var action in new[]{Gesture.Dance,Gesture.Settle})
                {
                    stage.gesture=action;
                    stage.framing=Framing.Motion;
                    stage.weather=Weather.Studio;
                    stage.Sample(-1,0);
                    for(int j=-59;j<=0;j++)stage.Sample(j/60f,1/60f);
                    var take=action==Gesture.Dance?samples:new SurfaceSamples(stage.actor,Path.Combine(folder,"settle.bin"));
                    int stride=action==Gesture.Dance?4:2;
                    for(int j=0;j<192/stride;j++)
                    {
                        for(int k=1;k<=stride;k++)stage.Sample((j*stride+k)/60f,1/60f);
                        stage.Compose(action==Gesture.Dance?j*7.5f-12:23);
                        stage.lens.Render();
                        yield return null;
                        stage.lens.Render();
                        Save(Path.Combine(folder,(action==Gesture.Dance?"":"settle-")+j.ToString("D3")+".jpg"));
                        take.Capture();
                        yield return null;
                    }
                    if(take!=samples)take.Dispose();
                }
                stage.gesture=Gesture.Touch;
                stage.framing=Framing.Pressure;
                stage.weather=Weather.Studio;
                using(var take=new SurfaceSamples(stage.actor,Path.Combine(folder,"touch.bin")))
                using(var trace=new StreamWriter(Path.Combine(folder,"pressure.csv")))
                {
                    for(int j=0;j<72;j++)
                    {
                        stage.Sample(j/30f,1f/30f);
                        stage.lens.Render();
                        yield return null;
                        stage.lens.Render();
                        Save(Path.Combine(folder,"touch-"+j.ToString("D3")+".jpg"));
                        take.Capture();
                        trace.WriteLine(stage.actor.contact.Metrics);
                        yield return null;
                    }
                }
                SurfaceSamples.CapturePoses(stage,Path.Combine(folder,"poses.bin"));
                foreach(var shot in new[]{Framing.Full,Framing.Eyes,Framing.Hair,Framing.Gem,Framing.Fabric,Framing.Beauty})
                {
                    stage.gesture=shot==Framing.Gem||shot==Framing.Eyes?Gesture.Rest:Gesture.Portrait;
                    stage.framing=shot;
                    foreach(var light in new[]{Weather.Studio,Weather.Sky,Weather.Rain,Weather.Sunset})
                    {
                        if(shot!=Framing.Beauty && light!=Weather.Studio)continue;
                        stage.weather=light;
                        stage.Sample(1.4f,0);
                        for(int k=1;k<=8;k++)stage.Sample(1.4f+k/60f,1/60f);
                        stage.lens.Render();
                        yield return null;
                        stage.lens.Render();
                        Save(Path.Combine(folder,shot.ToString()+light+".jpg"));
                        yield return null;
                    }
                }
                stage.lens.targetTexture=null;
                rt.Release();
                Destroy(tex); Destroy(rt);
            }
            File.WriteAllText(Path.Combine(path,"complete.txt"),Application.unityVersion);
            Application.Quit();
        }
    }
}
