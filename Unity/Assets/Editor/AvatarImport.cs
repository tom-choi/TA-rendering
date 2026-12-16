using System;
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

namespace Meridian.Editor
{
    public sealed class AvatarImport : AssetPostprocessor
    {
        void OnPreprocessTexture()
        {
            if (!assetPath.StartsWith("Assets/Local/")) return;
            var t = (TextureImporter)assetImporter;
            t.sRGBTexture = !assetPath.Contains("_Data");
            t.maxTextureSize = t.sRGBTexture ? 4096 : 2048;
            t.textureCompression = TextureImporterCompression.Uncompressed;
            t.mipmapEnabled = true;
            t.anisoLevel = 4;
            t.wrapMode = TextureWrapMode.Clamp;
        }

        internal static HumanBone[] Map(bool upperChest)
        {
            var bones = new List<HumanBone>();
            void Add(string target, string source) => bones.Add(new HumanBone
            {
                humanName = target, boneName = source, limit = new HumanLimit { useDefaultValues = true }
            });
            Add("Hips","hips"); Add("Spine","spine"); Add("Chest","chest");
            if (upperChest) Add("UpperChest","upperChest");
            Add("Neck","neck"); Add("Head","head");
            foreach (var side in new[]{"Left","Right"})
            {
                string suffix = "." + side[0];
                void Pair(string target,string source) => Add(side+target,source+suffix);
                Pair("Eye","eye"); Pair("Shoulder","shoulder"); Pair("UpperArm","upper_arm");
                Pair("LowerArm","lower_arm"); Pair("Hand","hand"); Pair("UpperLeg","upper_leg");
                Pair("LowerLeg","lower_leg"); Pair("Foot","foot"); Pair("Toes","toes");
                foreach (var digit in new[]{"Thumb","Index","Middle","Ring","Little"})
                    foreach (var joint in new[]{"Proximal","Intermediate","Distal"})
                        Pair(" "+digit+" "+joint,(digit+"_"+joint).ToLowerInvariant());
            }
            return bones.ToArray();
        }

        void OnPreprocessModel()
        {
            if (!assetPath.StartsWith("Assets/Local/")) return;
            var m=(ModelImporter)assetImporter;
            m.importBlendShapes=true;
            m.importBlendShapeNormals=ModelImporterNormals.Import;
            m.importNormals=ModelImporterNormals.Import;
            m.importTangents=ModelImporterTangents.CalculateMikk;
            m.importCameras=m.importLights=false;
            m.optimizeGameObjects=false;
            m.isReadable=true;
            m.materialImportMode=ModelImporterMaterialImportMode.ImportStandard;
            m.materialLocation=ModelImporterMaterialLocation.InPrefab;
            m.animationType=ModelImporterAnimationType.Human;
            m.avatarSetup=ModelImporterAvatarSetup.CreateFromThisModel;
            var hd=m.humanDescription;
            hd.human=Map(assetPath.Contains("Vesper"));
            hd.upperArmTwist=hd.lowerArmTwist=hd.upperLegTwist=hd.lowerLegTwist=.5f;
            hd.armStretch=hd.legStretch=.05f;
            m.humanDescription=hd;
        }
    }
}
