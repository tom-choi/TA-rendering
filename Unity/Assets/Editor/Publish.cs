using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEditor.Build.Reporting;
using UnityEngine;
using UnityEngine.SceneManagement;
using Object=UnityEngine.Object;

namespace Meridian.Editor
{
    public static class Publish
    {
        public const string Columns="name,valid,human,triangles,skinnedVertices,weightErrors,missingUV,shapeChannels,simulatedLinks,maxStretchMetres,capsules,projections,maxResidualMM,softRegions,peakSoftMM,wristDegrees,elbowDegrees,forearmRollDegrees,unmapped\n";
        public static void Validate(Performer actor)
        {
            var animator=actor.GetComponent<Animator>();
            if(!animator || !animator.isHuman || !animator.avatar.isValid) throw new Exception("Invalid Humanoid");
            var missing=new List<string>();
            for(int j=0;j<(int)HumanBodyBones.LastBone;j++)
            {
                var human=(HumanBodyBones)j;
                if(human==HumanBodyBones.Jaw || human==HumanBodyBones.UpperChest && actor.model>0) continue;
                if(!animator.GetBoneTransform(human)) missing.Add(human.ToString());
            }
            // Unity's default guessing can silently map a hair bone to the jaw.
            var mapping=animator.avatar.humanDescription.human.ToDictionary(b=>b.humanName,b=>b.boneName);
            foreach(var joint in AvatarImport.Map(actor.model==0))
                if(!mapping.TryGetValue(joint.humanName,out string actual) || actual!=joint.boneName)
                    throw new Exception($"Incorrect Human mapping {joint.humanName} to {actual} on {actor.name}");
            if(mapping.ContainsKey("Jaw")) throw new Exception("Jaw should use facial morphs");
            var renderers=actor.GetComponentsInChildren<SkinnedMeshRenderer>(true);
            int tris=0, weights=0, issues=0, missingUV=0;
            foreach(var r in renderers)
            {
                var m=r.sharedMesh;
                tris+=m.triangles.Length/3;
                if(m.uv.Length!=m.vertexCount)missingUV++;
                if(r.name.ToLowerInvariant().Contains("hair"))
                {
                    var xy=m.uv4;
                    var z=m.uv3;
                    if(xy.Length!=m.vertexCount || z.Length!=m.vertexCount)
                        throw new Exception("Missing strand field "+r.name);
                    for(int i=0;i<m.vertexCount;i++)
                    {
                        float len=xy[i].sqrMagnitude+z[i].y*z[i].y;
                        if(!float.IsFinite(len)||Math.Abs(len-1)>.005f)
                            throw new Exception("Invalid strand direction on "+r.name);
                    }
                }
                if(r.bones.Any(b=>b==null))throw new Exception("Null skin bone in "+r.name);
                foreach(var w in m.boneWeights)
                {
                    if(Math.Abs(w.weight0+w.weight1+w.weight2+w.weight3-1)>.0001) issues++;
                    weights++;
                }
            }
            float maxStep=0,maxDepth=0,wrist=0,elbow=0,roll=0,soft=0;
            int projections=0;
            foreach(Gesture gesture in Enum.GetValues(typeof(Gesture)))
            {
                actor.Pose(gesture,0);
                actor.Face(Expression.Neutral);
                actor.springs.Reset();
                for(int i=1;i<=90;i++)
                {
                    actor.Pose(gesture,i/30f);
                    actor.springs.Step(1/30f,i/30f,18);
                    wrist=Mathf.Max(wrist,actor.WristDegrees);
                    elbow=Mathf.Max(elbow,actor.ElbowDegrees);
                    roll=Mathf.Max(roll,actor.RollDegrees);
                    soft=Mathf.Max(soft,actor.springs.Tissue.PeakMM);
                    if(wrist>42.01f || elbow>125 || roll>105.01f ||
                       (gesture==Gesture.Crouch && actor.WristDegrees>24.01f))
                        throw new Exception($"Joint angles outside range on {actor.name} {gesture}");
                    if(!float.IsFinite(actor.springs.PeakDegrees)||actor.springs.PeakDegrees>28.01f ||
                       actor.springs.PeakStretch>.0001f) throw new Exception("Spring constraint failure");
                }
                if(actor.springs.PeakResidualMM>0)
                    Debug.Log($"CONTACT {actor.name} {gesture} {actor.springs.WorstContact} {actor.springs.PeakResidualMM} mm");
                maxDepth=Mathf.Max(maxDepth,actor.springs.PeakResidualMM);
                projections+=actor.springs.Projections;
                maxStep=Mathf.Max(maxStep,actor.springs.PeakStretch);
                foreach(var r in renderers)
                {
                    var m=new Mesh();
                    r.BakeMesh(m);
                    if(m.vertices.Any(v=>!float.IsFinite(v.sqrMagnitude)||v.magnitude>4))
                        throw new Exception("Non-finite or unbounded deformation on "+r.name);
                    Object.DestroyImmediate(m);
                }
            }
            if(soft<1 || soft>10.01f)throw new Exception("Check tissue travel on "+actor.name);
            if(maxDepth>.01f)throw new Exception($"Unresolved spring contact on {actor.name} ({maxDepth} mm)");
            string result=$"{actor.name},{animator.avatar.isValid},{animator.isHuman},{tris},{weights},{issues},{missingUV},{actor.ShapeCount},{actor.springs.Count},{maxStep:G5},{actor.springs.CapsuleCount},{projections},{maxDepth:G5},{actor.springs.Tissue.Count},{soft:F3},{wrist:F2},{elbow:F2},{roll:F2},{string.Join("|",missing)}";
            File.AppendAllText(Proof.Work+"unity.csv",result+"\n");
            Debug.Log("VALIDATED "+result);
            if(issues+missingUV+missing.Count>0) throw new Exception("Avatar audit failed: "+result);
        }

        [MenuItem("Meridian/Rebuild showcase")]
        public static void Scenes()
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
            var lights=Studio.Setup();
            File.WriteAllText(Proof.Work+"unity.csv",Columns);
            var scenes=new List<EditorBuildSettingsScene>();
            for(int k=0;k<3;k++)
            {
                var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
                var stage=Gallery.Build(k,lights);
                var actor=stage.actor;
                Validate(actor);
                actor.Pose(Gesture.Rest,0);
                actor.springs.Reset();
                actor.Face(Expression.Neutral);
                var file=Studio.Output+actor.name;
                PrefabUtility.SaveAsPrefabAssetAndConnect(actor.gameObject,file+".prefab",InteractionMode.AutomatedAction);
                stage.lens.tag="MainCamera";
                stage.lens.enabled=true;
                stage.lens.aspect=16/9f;
                stage.Compose(0);
                if(!EditorSceneManager.SaveScene(scene,file+".unity")) throw new IOException(file);
                scenes.Add(new EditorBuildSettingsScene(file+".unity",true));
            }
            EditorBuildSettings.scenes=scenes.ToArray();
            AssetDatabase.SaveAssets();
        }
        public static void Player()
        {
            Scenes();
            string path=Environment.GetEnvironmentVariable("MERIDIAN_PLAYER");
            if(string.IsNullOrEmpty(path)) path=Proof.Work+"player";
            Directory.CreateDirectory(path);
            var options=new BuildPlayerOptions {
                scenes=EditorBuildSettings.scenes.Select(x=>x.path).ToArray(),
                locationPathName=Path.Combine(path,"Meridian.exe"),
                target=BuildTarget.StandaloneWindows64,
                options=BuildOptions.StrictMode
            };
            var report=BuildPipeline.BuildPlayer(options);
            if(report.summary.result!=BuildResult.Succeeded)
                throw new Exception("Player build failed: "+report.summary.result);
        }
    }
}
