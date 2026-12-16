using UnityEngine;

namespace Meridian
{
    public enum Weather { Studio, Orbit, Rain, Sky, Sunset, Horizon }

    [CreateAssetMenu(menuName="Meridian/Lighting")]
    public sealed class LightRig : ScriptableObject
    {
        public Weather weather;
        public Color key=Color.white,shadow=new Color(.7f,.69f,.84f),fill=new Color(.9f,.85f,1);
        public Color rim=new Color(.62f,.85f,1),fog=new Color(.49f,.62f,.92f);
        public Vector3 direction=new Vector3(.47f,.5f,.69f);
        [Range(.01f,1)] public float rimWidth=.33f;
        [Range(0,3)] public float rimPower=.43f;
        [Range(0,1)] public float softness=.13f,fillPower=.17f,fogPower=.07f;
        public Vector3 fogCentre=new Vector3(0,.35f,0);
        [Min(.01f)] public float fogRadius=1.2f;
        [Range(0,2)] public float particles=1,flare=1,rings=1;

        public void Apply(float time)
        {
            Shader.SetGlobalInt("_Weather",(int)weather);
            Shader.SetGlobalFloat("_Clock",time);
            Shader.SetGlobalVector("_KeyDir",direction.normalized);
            Shader.SetGlobalColor("_Key",key);
            Shader.SetGlobalColor("_Shadow",shadow);
            Shader.SetGlobalColor("_Fill",fill);
            Shader.SetGlobalColor("_Rim",rim);
            Shader.SetGlobalColor("_Fog",fog);
            Shader.SetGlobalVector("_FogBall",new Vector4(fogCentre.x,fogCentre.y,fogCentre.z,Mathf.Max(.01f,fogRadius)));
            Shader.SetGlobalVector("_LightControls",new Vector4(rimWidth,rimPower,softness,fillPower));
            Shader.SetGlobalVector("_Fx",new Vector4(fogPower,particles,flare,rings));
        }
        public void Preset(Weather w)
        {
            weather=w;
            if(w==Weather.Rain)
            {
                key=new Color(.58f,.7f,.97f); shadow=new Color(.27f,.33f,.55f);
                fill=new Color(.35f,.67f,1); rim=new Color(.29f,.77f,1);
                direction=new Vector3(.83f,.47f,-.56f); rimWidth=.48f; rimPower=1.06f;
                fogPower=.15f;fillPower=.11f;
            }
            if(w==Weather.Sky)
            {
                key=new Color(1.12f,1.09f,1.04f); shadow=new Color(.68f,.8f,1);
                direction=new Vector3(.52f,.69f,.4f); fill=new Color(.6f,.83f,1);
                rim=new Color(1,.98f,.87f); rimPower=.51f; softness=.075f;
            }
            if(w==Weather.Sunset)
            {
                key=new Color(1.24f,.91f,.66f); shadow=new Color(.56f,.42f,.63f);
                fill=new Color(1,.55f,.37f);rim=new Color(1,.49f,.19f);fog=new Color(1,.37f,.17f);
                direction=new Vector3(.86f,.44f,.17f);rimWidth=.45f;rimPower=.96f;fillPower=.27f;fogPower=.2f;
            }
            if(w==Weather.Orbit || w==Weather.Horizon)
            {
                key=new Color(1.02f,1.05f,1.12f);shadow=new Color(.61f,.65f,.85f);
                fill=new Color(.6f,.8f,1);direction=new Vector3(.65f,.31f,.68f);
                rim=new Color(.58f,.93f,1);rimPower=.77f;rimWidth=.38f;
            }
        }
    }
}
