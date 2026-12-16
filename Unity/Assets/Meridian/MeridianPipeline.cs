using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RendererUtils;

namespace Meridian
{
    [CreateAssetMenu(menuName="Rendering/Meridian SRP")]
    public sealed class MeridianPipeline : RenderPipelineAsset
    {
        public override System.Type pipelineType => typeof(Forward);
        public override string renderPipelineShaderTag => "Meridian";
        public Material sky;
        public Material atmosphere;
        protected override RenderPipeline CreatePipeline() => new Forward(this);

        sealed class Forward : RenderPipeline
        {
            readonly MeridianPipeline asset;
            public Forward(MeridianPipeline asset) { this.asset=asset; }
            protected override void Render(ScriptableRenderContext context,List<Camera> cameras)
            {
                BeginContextRendering(context,cameras);
                foreach(var camera in cameras)
                {
                    if(!camera.TryGetCullingParameters(out var cp)) continue;
                    BeginCameraRendering(context,camera);
                    cp.cullingOptions &= ~CullingOptions.OcclusionCull;
                    var cull=context.Cull(ref cp);
                    context.SetupCameraProperties(camera);
                    using var cmd=new CommandBuffer { name="Meridian" };
                    cmd.ClearRenderTarget(true,true,camera.backgroundColor);
                    void Full(Material material)
                    {
                        if(material && camera.cameraType==CameraType.Game)
                            cmd.DrawProcedural(Matrix4x4.identity,material,0,MeshTopology.Triangles,3);
                    }
                    void Draw(string pass,bool alpha=false)
                    {
                        var desc=new RendererListDesc(new ShaderTagId(pass),cull,camera)
                        {
                            sortingCriteria=alpha?SortingCriteria.CommonTransparent:SortingCriteria.CommonOpaque,
                            renderQueueRange=alpha?RenderQueueRange.transparent:RenderQueueRange.opaque
                        };
                        cmd.DrawRendererList(context.CreateRendererList(desc));
                    }
                    Full(asset.sky);
                    Draw("SRPDefaultUnlit");
                    Draw("Meridian");
                    Draw("Ink");
                    Draw("Meridian",true);
                    Full(asset.atmosphere);
                    context.ExecuteCommandBuffer(cmd);

                    context.Submit();
                    EndCameraRendering(context,camera);
                }
                EndContextRendering(context,cameras);
            }
        }
    }
}
