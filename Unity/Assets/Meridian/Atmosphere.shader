Shader "Meridian/Atmosphere"
{
    SubShader { Pass {
        Cull Off ZWrite Off ZTest Always Blend One One
        HLSLPROGRAM
        #pragma target 4.5
        #pragma vertex fullscreen
        #pragma fragment atmosphere
        #include "UnityCG.cginc"
        #include "SkyCommon.hlsl"
        float3 rain(float2 pos,float scale,float offset)
        {
            float2 p=spin(pos,.154)*float2(67,6)*scale;
            p.y+=_Clock*13.2*scale+offset;
            float2 id=floor(p);
            float2 q=frac(p)-.15-.7*pairHash(id);
            float speed=hash(id+2);
            float streak=exp(-abs(q.x)*23-abs(q.y)*9);
            return float3(.41,.73,.96)*streak*step(.76,speed)*(.23+.31*speed);
        }
        float3 ember(float2 pos,float scale)
        {
            float2 p=pos*scale+float2(.42,-1.19)*_Clock;
            float2 id=floor(p);
            float2 d=frac(p)-.15-.7*pairHash(id);
            d.x+=.075*sin(_Clock*2+id.y);
            float f=hash(id+2);
            float r=length(d*float2(1.42,1));
            float e=exp(-r*18)*.43+exp(-r*r*1814)*1.3;
            return e*step(.69,f)*float3(1,.58,.18)*(.72+.28*sin(_Clock*3+id.x));
        }
        float3 shard(float2 pos,float scale)
        {
            float2 p=pos*scale+float2(-.093,-.18)*_Clock;
            float2 id=floor(p);
            float h=hash(id);
            float2 d=spin(frac(p)-.16-.68*pairHash(id),h*24+_Clock*.39);
            float sd=abs(d.x)*1.66+abs(d.y);
            float tri=max(abs(d.x)*1.8+d.y,-d.y*1.71);
            float shape=lerp(sd,tri,step(.5,hash(id-4)));
            float facet=smoothstep(.063,.052,shape)*(.4+.6*step(0,d.x));
            float halo=exp(-sd*18);
            return step(.71,h)*(facet+halo*.66)*lerp(float3(.23,.63,1),float3(1,.93,.81),h);
        }
        float4 atmosphere(Out i):SV_Target
        {
            float2 p=coordinates(i);
            float weight=lerp(.09,1,smoothstep(.14,.4,length(p*float2(1.1,.8)-float2(0,.09))));
            float3 c=0;
            if(_Weather==2) c=rain(p,.7,0)+rain(p,1.33,1.43);
            if(_Weather==4) c=ember(p,12)+ember(p,5.4);
            if(_Weather==3) c=spark(p,8,_Clock,.23,.093)*.19;
            if(_Weather==1 || _Weather==5)
            {
                c=shard(p,7)*.61+spark(p,13,_Clock,.16,.034)*.72;
                if(_Weather==1)c+=shard(p,3.8)*.85;
            }
            return float4(c*weight*_Fx.y,0);
        }
        ENDHLSL
    }}
}
