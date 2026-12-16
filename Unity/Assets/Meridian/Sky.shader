Shader "Meridian/Sky"
{
    SubShader { Pass {
        Cull Off ZWrite Off ZTest Always
        HLSLPROGRAM
        #pragma target 4.5
        #pragma vertex fullscreen
        #pragma fragment sky
        #include "UnityCG.cginc"
        #include "SkyCommon.hlsl"
        float3 galaxy(float2 p)
        {
            float2 q=spin(p+float2(-.28,-.21),-.49);
            q.y+=.13*sin(q.x*4.9);
            float f=fbm(q*4+_Clock*.003);
            float dust=fbm(q*13+2.4*f);
            float cloud=exp(-abs(q.y+.39*(f-.5))*5.9);
            float density=cloud*pow(saturate(1.24*f+.73*dust-.31),2);
            float stars=pow(hash(floor(p*652)),9);
            float3 sky=lerp(float3(.013,.022,.066),float3(.047,.077,.164),f);
            sky+=density*(.21+1.6*dust)*lerp(float3(.067,.24,.54),float3(.49,.32,.65),f*f);
            sky+=cloud*stars*(.07+.29*dust)*float3(.6,.86,1);
            sky+=spark(p,103,_Clock,.22,.061)*.69+spark(p,29,_Clock,.15,.034)+spark(p,8,_Clock,.118,.024);
            return sky;
        }
        float3 orbit(float2 p)
        {
            float2 centre=p-float2(.25,.56);
            float a=atan2(centre.y,centre.x)+_Clock*.027;
            float r=length(centre);
            float tick=(abs(frac(a*57.296)-.5)<.047)?1:0;
            float major=(abs(frac(a*5.7296-.45)-.5)<.007)?1:0;
            float marks=tick*step(abs(r-.862),.007)+major*step(abs(r-.862),.021);
            float lines=curve(r-.88,.0011)+.52*curve(r-.843,.00012)+.37*curve(r-.752,.0001);
            lines+=.74*curve(r-.865,.00012)*step(.82,frac(a*1.592));
            float2 ellipse=spin(p-float2(.17,.23),.41)*float2(.88,1.46);
            lines+=.42*curve(length(ellipse)-.774,.00018);
            float pointGlow=exp(-480*abs(r-.88))*pow(saturate(cos(a*7)),61);
            float dots=curve(r-.73,.0014)*pow(saturate(sin(a*96)),5);
            return (marks*.77+lines+dots+pointGlow*2)*float3(.63,.89,1)*_Fx.w;
        }
        float3 planet(float2 p,bool tilted)
        {
            float2 q=tilted?p-float2(-1.41,-1.04):p-float2(0,-3.88);
            float d=length(q)-(tilted?1.388:3.56);
            float3 glow=pow(saturate(1-abs(d)*2.3),3)*float3(.17,.31,.62);
            glow+=exp(-abs(d)*21)*float3(.35,.69,1)+exp(-abs(d)*119)*float3(.8,.94,1);
            if(d<0)
            {
                float n=fbm(float2(atan2(q.x,q.y)*21,sqrt(abs(d))*18));
                float3 earth=lerp(float3(.13,.29,.54),float3(.8,.93,1),smoothstep(.31,.8,n));
                glow+=lerp(earth,1,exp(d*5))*(tilted?.89:.7);
            }
            return glow;
        }
        float3 sun(float2 p)
        {
            float2 q=p-float2(-.49,.32);
            float r=length(q);
            float flare=.34*exp(-r*5)+.84*exp(-r*21)+.5*exp(-abs(q.y)*215-abs(q.x)*3);
            flare+=.26*exp(-abs(r-.195)*98);
            float3 bloom=float3(1,.89,.59)*flare;
            [unroll]for(int i=1;i<=6;i++)
            {
                float x=hash(float2(i,6));
                float d=length(p-float2(.49,-.32)*(x*1.93-.78));
                bloom+=(.049*smoothstep(x*.1,x*.093,d)+.04*curve(d-x*.1,.002))*float3(x,.63,1-x);
            }
            return bloom*_Fx.z;
        }
        float4 sky(Out i):SV_Target
        {
            float2 p=coordinates(i);
            float y=i.uv.y;
            float3 c=0;
            if(_Weather==0)
            {
                c=lerp(float3(.61,.71,.81),float3(.19,.23,.35),smoothstep(-.1,1,y));
                c+=float3(.24,.22,.27)*exp(-3.1*length(p+float2(.19,.04)));
            }
            else if(_Weather==1||_Weather==5)
            {
                c=galaxy(p);
                if(_Weather==1)c+=orbit(p);
                else
                {
                    float dist=length(p-float2(-.59,.63))-.89;
                    float dots=curve(dist,.002)*pow(saturate(cos(atan2(p.y-.63,p.x+.59)*148+_Clock)),8);
                    c+=float3(.4,.65,.95)*(dots+.27*curve(dist,.0001))*_Fx.w;
                }
                c+=planet(p,_Weather==1);
            }
            else if(_Weather==2)
            {
                c=lerp(float3(.037,.096,.17),float3(.004,.009,.04),y);
                float halo=exp(-4.3*length(p+float2(.22,-.22)));
                c+=float3(.075,.26,.8)*halo+float3(.08,.24,.5)*pow(halo,3);
                c+=float3(.05,.08,.12)*fbm(p*7+.04*_Clock);
            }
            else if(_Weather==3)
            {
                c=lerp(float3(.91,.953,1),float3(.032,.32,.81),smoothstep(-.2,.95,y));
                c+=smoothstep(.5,.76,fbm(p*float2(3,7)+_Clock*.015))*.21+sun(p);
            }
            else
            {
                c=lerp(float3(.99,.63,.47),float3(.19,.055,.093),smoothstep(.07,.99,y));
                c+=float3(.82,.39,.095)*exp(-4.6*length(p+float2(.38,.018)));
                c+=float3(.13,.072,.03)*fbm(p*float2(3,14)+.009*_Clock);
                c+=.24*exp(-10*abs(p.y+.21));
            }
            c*=1-.27*smoothstep(.44,1.14,length(p));
            return float4(c,1);
        }
        ENDHLSL
    }}
}
