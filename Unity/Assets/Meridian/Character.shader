Shader "Meridian/Character"
{
    Properties
    {
        _MainTex("Paint",2D)="white"{}
        [NoScaleOffset] _Mask("Visibility / curvature / thickness",2D)="white"{}
        [NoScaleOffset] _Flow("Strand vector / shift",2D)="gray"{}
        [NoScaleOffset] _FaceSDF("Left and right shadow",2D)="gray"{}
        _Tint("Tint",Color)=(1,1,1,1)
        _Receive("Light reception",Range(0,2))=1
        _EyeReceive("Painted iris reception",Range(0,2))=1
        [Enum(UnityEngine.Rendering.CullMode)] _Cull("Culling",Float)=0
        _Roughness("Roughness",Range(.06,1))=.54
        _Metal("Metalness",Range(0,1))=0
        _Spec("Lustre",Range(0,2))=.22
        _Band0("Ring cyan",Color)=(.34,.91,1,1)
        _Band1("Ring lavender",Color)=(.78,.61,1,1)
        _Band2("Ring rose",Color)=(1,.42,.78,1)
        _Band3("Ring blue",Color)=(.32,.51,1,1)
        _Shift("Ring elevation",Range(-.09,.09))=0
        _Width("Ring width",Range(.004,.08))=.022
        _Chroma("Ring colour",Range(0,2))=.82
        _Ring("Ring strength",Range(0,2))=.85
        _Fire("Dispersion",Range(0,3))=1
        _Skin("Skin softness",Range(0,1))=0
        _Warmth("Skin scatter tint",Range(0,1))=.58
        _Satin("Satin sheen",Range(0,1))=0
        _Film("Iridescent fibre",Range(0,1))=0
        _Clasp("Original clasp",Range(0,1))=0
        _Edge("Outline mm",Range(0,2))=.17
        _Ink("Ink",Color)=(.12,.08,.17,1)
        [HideInInspector] _Kind("Surface",Float)=0
        [HideInInspector] _Model("Model",Float)=0
        [HideInInspector] _Eye("Eye centre and sizes",Vector)=(0,0,1,1)
        [HideInInspector] _ZWrite("Depth",Float)=1
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry" }
        HLSLINCLUDE
        #include "UnityCG.cginc"
        #include "Look.hlsl"
        ENDHLSL
        Pass
        {
            Tags { "LightMode"="Meridian" }
            Cull [_Cull] ZWrite [_ZWrite]
            Blend SrcAlpha OneMinusSrcAlpha
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex vert
            #pragma fragment frag
            ENDHLSL
        }
        Pass
        {
            Tags { "LightMode"="Ink" }
            Cull Front ZWrite Off ZTest LEqual
            Blend SrcAlpha OneMinusSrcAlpha
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex inkVert
            #pragma fragment inkFrag
            struct LineVertex { float4 pos:SV_POSITION; float2 uv:TEXCOORD0; };
            LineVertex inkVert(Input i)
            {
                LineVertex o;
                float4 v=UnityObjectToClipPos(i.vertex);
                float3 n=mul((float3x3)UNITY_MATRIX_V,UnityObjectToWorldNormal(i.normal));
                float2 d=n.xy*float2(UNITY_MATRIX_P._m00,UNITY_MATRIX_P._m11)*_Edge*.001;
                // Keep the stroke under 0.55 screen pixels even in the macro lens.
                float pixels=length(d*_ScreenParams.xy)*.5/max(.001,v.w);
                v.xy+=d*min(1,.55/max(pixels,.001));
                #if defined(UNITY_REVERSED_Z)
                    v.z-=.000003*v.w;
                #else
                    v.z+=.000003*v.w;
                #endif
                o.pos=v;
                o.uv=i.uv;
                return o;
            }
            half4 inkFrag(LineVertex i):SV_Target
            {
                clip(_Edge-.001);
                float3 dye=tex2D(_MainTex,i.uv).rgb*_Tint.rgb;
                return half4(lerp(_Ink.rgb,dye,.59)*lerp(1,_Shadow.rgb,.21),.41);
            }
            ENDHLSL
        }
    }
}
