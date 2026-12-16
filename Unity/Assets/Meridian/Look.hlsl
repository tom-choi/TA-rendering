#ifndef MERIDIAN_LOOK
#define MERIDIAN_LOOK
sampler2D _MainTex, _Flow, _Mask, _FaceSDF;
float4 _Tint, _Eye, _Ink, _Band0, _Band1, _Band2, _Band3;
float _Kind, _Model, _Receive, _Roughness, _Metal, _Spec, _Shift, _Width, _Chroma, _Ring, _Fire, _Edge;
float4 _Key, _Shadow, _Fill, _Fog, _Rim, _FogBall, _LightControls, _Fx, _HeadRight, _HeadForward, _Expression;
float3 _KeyDir;
float _Skin, _Warmth;
float _Clock, _EyeReceive, _Satin, _Film, _Clasp, _FlowReview;

struct Input
{
    float4 vertex:POSITION;
    float3 normal:NORMAL;
    float2 uv:TEXCOORD0;
    float2 bind:TEXCOORD1;
    float2 depth:TEXCOORD2;
    float2 strand:TEXCOORD3;
    float2 compression:TEXCOORD4;
};
struct Interp
{
    float4 pos:SV_POSITION;
    float2 uv:TEXCOORD0;
    float3 normal:TEXCOORD1;
    float3 world:TEXCOORD2;
    float3 rest:TEXCOORD3;
    float3 strand:TEXCOORD4;
    float2 compression:TEXCOORD5;
};
Interp vert(Input i)
{
    Interp o;
    o.pos=UnityObjectToClipPos(i.vertex);
    o.uv=i.uv;
    o.world=mul(unity_ObjectToWorld,i.vertex).xyz;
    o.normal=UnityObjectToWorldNormal(i.normal);
    o.rest=float3(i.bind,i.depth.x);
    o.strand=float3(i.strand,i.depth.y);
    o.compression=i.compression;
    return o;
}

float sq(float x){return x*x;}
float glint(float2 p,float scale)
{
    p=abs(p)/scale;
    return saturate(1.0-p.x-p.y-14.0*p.x*p.y);
}
float3 spectrum(float t)
{
    t=saturate(t)*3;
    return lerp(lerp(lerp(_Band0.rgb,_Band1.rgb,saturate(t)),_Band2.rgb,saturate(t-1)),_Band3.rgb,saturate(t-2));
}
float3 fresnel(float c,float3 f0){return f0+(1-f0)*pow(1-saturate(c),5);}
float3 ggx(float3 n,float3 l,float3 v,float3 albedo,float metal,float rough)
{
    float3 h=normalize(l+v);
    float nl=saturate(dot(n,l)),nv=max(.02,saturate(dot(n,v)));
    float nh=saturate(dot(n,h)),a2=pow(max(.1,rough),4);
    float distribution=a2/(UNITY_PI*sq(nh*nh*(a2-1)+1)+1e-5);
    float k=sq(rough+1)*.125;
    float visibility=.25/(lerp(nl,1,k)*lerp(nv,1,k));
    return nl*distribution*visibility*fresnel(dot(v,h),lerp(.04,albedo,metal));
}

float3 crystalEye(float3 paint,float2 p,float3 v,float side)
{
    // Evaluate the back of the iris through a moving corneal surface.
    float2 view=float2(dot(v,_HeadRight.xyz),v.y);
    float2 q=p-view*.16-_Expression.zw*.16;
    float r=length(q);
    float a=atan2(q.y,q.x);
    float3 hue=_Model<.5?float3(.58,.37,1):(_Model<1.5?float3(1,.19,.14):float3(.54,.81,.29));
    float3 deep=lerp(float3(.12,.07,.28),hue,.23);
    float3 base=lerp(hue*1.12,deep,smoothstep(-.84,.54,q.y));
    float rays=pow(abs(cos(19*a+sin(a*9)+r*3)),6)*.27+pow(abs(sin(33*a-r*2)),2)*.09;
    float caustic=.73*pow(saturate(-q.y+.16),2)*(1-smoothstep(.65,.98,r));
    base+=hue*rays+caustic*lerp(float3(.65,.97,1),float3(1,.9,.36),step(.5,_Model))*.85;
    base=lerp(base,deep,smoothstep(.76,1,r));
    base=lerp(base,deep*.45,1-smoothstep(.29,.36,length(q*float2(1.27,1))));
    base+=spectrum(.5+q.x*.6)*.32*exp(-sq((r-.42)*21));
    base+=.7*glint(q+float2(-.28,.42),.27)+.43*glint(q+float2(.39,.59),.19);
    float2 spec=p-float2(-.32,.29)-view*.37;
    float shine=glint(spec,.52)+smoothstep(.165,.109,length(spec))+.91*smoothstep(.083,.05,length(spec-float2(.51,.14)));
    float3 result=lerp(base,paint,.24)+shine*float3(1,1.06,1.14);
    result+=.7*glint(p+float2(.26,-.25)-view*.29,.49);
    result+=.27*exp(-sq((r-.79)*24))*saturate(-q.y);
    return result;
}
float3 jewel(float2 uv,float3 n,float3 v)
{
    float2 p=uv*2-1;
    float3 ray=refract(-v,n,.63);
    float2 offset=ray.xy*.58/(abs(ray.z)+.37);
    float3 fire=0;
    [unroll] for(int j=0;j<3;j++)
    {
        float2 q=p+offset*(.75+.16*j);
        float a=atan2(q.y,q.x);
        float r=length(q);
        float facet=floor((a+UNITY_PI)*2.546);
        float phase=facet*2.39+.72*r+v.x*4+v.y*3;
        float internal=cos(phase)*.5+.5;
        fire[j]=.23+.68*internal+.48*pow(abs(sin(a*8+r*2+v.x)),12);
    }
    float3 hue=_Model<.5?float3(.52,.67,1):(_Model<1.5?float3(1,.1,.23):float3(1,.71,.26));
    float sparkle=pow(saturate(dot(reflect(-v,n),normalize(float3(.5,.52,1)))),42);
    return lerp(hue*.51,fire*(hue+.27),.72)+sparkle+(glint(p+offset*.5+float2(.32,-.23),.35)+glint(p+float2(-.39,.3),.21));
}

half4 frag(Interp i, bool front:SV_IsFrontFace):SV_Target
{
    float3 n=normalize(i.normal)*(front?1:-1);
    float3 v=normalize(_WorldSpaceCameraPos.xyz-i.world);
    float3 l=normalize(_KeyDir);
    float3 h=normalize(l+v);
    float3 paint=tex2D(_MainTex,i.uv).rgb*_Tint.rgb;
    float3 mask=tex2D(_Mask,i.uv).rgb;
    float3 p=i.rest;
    float nv=saturate(dot(n,v)),nl=dot(n,l);
    float ramp=smoothstep(.08-_LightControls.z,.08+_LightControls.z,nl);
    float alpha=1,receive=_Receive;
    float edge=1-nv;
    float rim=smoothstep(1-_LightControls.x,1,edge)*_LightControls.y;
    rim*=.25+.75*saturate(dot(n,l)+.4);
    float metal=_Metal;
    float lightAO=lerp(.84,1,mask.r);
    float3 extra=0;
    int kind=(int)_Kind;
    if(kind==1 || kind==9) // face, continuous lip atlas
    {
        float2 st=(p.xy-float2(0,_Eye.y))/float2(.22,.22)+.5;
        float3 field=tex2D(_FaceSDF,saturate(st)).rgb;
        float threshold=dot(l,_HeadRight.xyz)>0?field.r:field.g;
        float angle=acos(clamp(dot(normalize(l.xz+.00001),normalize(_HeadForward.xz+.00001)),-1,1))/UNITY_PI;
        float feather=.04+.055*_Skin;
        float shade=smoothstep(angle-feather,angle+feather,threshold);
        ramp=lerp(.37,1,shade);
        lightAO=.99;
        rim=0;
        float2 cheek=float2(abs(p.x)-.046,p.y-_Eye.y+.028);
        paint=lerp(paint,float3(1,.37,.47),(.065+_Expression.x*.34)*exp(-dot(cheek*float2(42,69),cheek*float2(42,69))));
        extra+=field.b*.06;
        if(_Model<1.5)
        {
            float2 q=float2(p.x-sign(p.x)*_Eye.x,p.y-_Eye.y)/_Eye.zw;
            float r=length(q);
            float visible=1-smoothstep(.80,1.02,r);
            visible*=saturate((p.z<-.11?1:0)*(1-_Expression.y));
            visible*=(1-smoothstep(.43,.85,q.y));
            receive=lerp(receive,_EyeReceive,visible);
            float sclera=(1-smoothstep(1.26,1.98,r))*smoothstep(.69,.84,r)*smoothstep(.58,.85,paint.g);
            paint*=1-.17*sclera*smoothstep(-.36,.75,q.y);
            float3 iris=crystalEye(paint,q,v,sign(p.x));
            paint=lerp(paint,iris,visible);
            extra+=visible*.055;
        }
    }
    if(kind==2) // anisotropic hair
    {
        float4 flow=tex2D(_Flow,i.uv);
        float3 baked=2*flow.xyz-1;
        float3 guide=normalize(i.strand+1e-6);
        float confidence=smoothstep(.12,.7,dot(i.strand,i.strand));
        float trust=smoothstep(.54,.93,dot(baked,guide));
        float3 dir=normalize(lerp(guide,baked,.62*trust)+1e-6);
        float3 up=cross(_HeadRight.xyz,_HeadForward.xyz);
        float3 axis=_HeadRight.xyz*dir.x+up*dir.z-_HeadForward.xyz*dir.y;
        // Project again on the moving skin. Fade the anisotropic lobe at
        // grazing or degenerate tangents instead of normalizing a zero vector.
        float3 tangent=axis-n*dot(axis,n);
        float valid=confidence*smoothstep(.05,.53,dot(tangent,tangent));
        float3 strand=normalize(tangent+1e-6);
        if(_FlowReview>.5)return half4(.5+.5*axis,1);
        float shift=(flow.w-.5)*trust;
        float level=_Eye.y+(_Model<.5?.082:(_Model<1.5?.08:.075));
        float curve=(p.y-level-_Shift+sq(p.x)*1.67+.135*dot(v,_HeadRight.xyz)*p.x+
                     .015*shift+.017*dot(up,v)+.012*dot(up,l)+.007*valid*dot(axis,h))/max(_Width,.001);
        float th=dot(strand,h);
        float primary=pow(saturate(1-sq(th+.16)),8);
        float secondary=pow(saturate(1-sq(th-.27)),13);
        float sheen=exp(-sq(curve)*1.52)*lerp(.6,.36+.64*primary,valid);
        float ridge=exp(-sq(curve-.1)*12)*(.52+shift)*lerp(.7,.5+.5*secondary,valid);
        float3 band=spectrum(.43-curve*.48+shift*.42+.13*valid*dot(axis,v));
        float coverage=smoothstep(.14,.51,dot(paint,float3(.33,.42,.25)))*smoothstep(.03,.61,nv);
        float3 reflectance=lerp(1,band,_Chroma);
        paint*=1-.195*coverage*sheen;
        extra+=_Ring*coverage*(sheen*reflectance*.44+ridge*.18+.071*valid*secondary*band);
        paint*=lerp(float3(.83,.82,.98),1,smoothstep(-.117,.048,p.y-_Eye.y));
        lightAO=lerp(.91,1,mask.r);
        rim*=.85;
    }
    if(kind==3)
    {
        float2 q=(i.uv-.5)*2;
        q.x*=sign(p.x);
        paint=crystalEye(paint,q,v,sign(p.x));
        paint*=1-.17*smoothstep(-.22,.55,q.y);
        extra+=.023;
        ramp=.95;rim=0;
    }
    if(kind==4)
    {
        paint=lerp(float3(1,.96,.98),float3(.61,.53,.71),smoothstep(_Eye.y-.002,_Eye.y+.013,p.y));
        ramp=.97;rim=0;
    }
    if(kind==10) {rim=0;ramp=.94;}

    float specWeight=_Spec;
    if(_Satin>0)
    {
        // Aurelia's tattoo, exposed skin and dark cloth share the same atlas.
        float fabric=1-_Skin*smoothstep(.18,.45,paint.g);
        float facing=saturate(dot(n,h));
        float weave=pow(facing,8)*(.35+.65*pow(1-abs(dot(h,float3(0,1,0))),2));
        float film=.5+.5*sin(nv*8.3+2.5*mask.g+1.7*dot(v,l));
        float3 fibre=spectrum(film);
        float grazing=pow(edge,1.75);
        extra+=fabric*(_Satin*(.19*weave+.065*grazing)+_Film*fibre*(.19*grazing+.065*weave));
        if(_Model>1.5)paint=lerp(paint,paint*(.88+.1*fibre),_Film*(.49+.51*edge));
        specWeight*=lerp(.14,1,fabric);
        metal*=fabric;
        rim*=lerp(.3,.68,fabric);
    }
    if(_Clasp>0)
    {
        // The source star and heart are painted on the clothing. Rowan's
        // centre is deliberately open. Shade only the gold ring and bells.
        float2 q=p.xy;
        float region=0;
        if(_Model<.5)
        {
            q=(q-float2(0,1.166))/.037;
            region=smoothstep(.56,.91,min(paint.r,paint.g))*(1-smoothstep(.91,1.19,length(q)));
        }
        else if(_Model<1.5)
        {
            q=(q-float2(0,1.368))/.019;
            region=smoothstep(.08,.38,paint.r-max(paint.g,paint.b))*(1-smoothstep(.91,1.3,length(q)));
        }
        else
        {
            q.y-=1.331;
            region=smoothstep(.064,.24,paint.r-paint.b)*(1-smoothstep(.014,.021,abs(q.y)))*
                   (1-smoothstep(.088,.11,abs(q.x)));
            q.x-=sign(q.x)*.072*step(.04,abs(q.x));
            q/=.015;
        }
        region*=step(p.z,-.1);
        float3 facet=normalize(n+float3(-q.x,q.y,0)*.43);
        float3 prism=jewel(.5+.5*q,facet,v);
        float influence=region*saturate(_Fire);
        paint=lerp(paint,prism,influence*(_Model>1.5?.26:.54));
        extra+=region*_Fire*(_Model>1.5?.57:1)*(.21*prism+.075*spectrum(.5+.5*dot(facet,v)));
        lightAO=lerp(lightAO,1,influence);
    }
    // Face SDF keeps the graphic planes. On the body, combine a broad
    // wrapped diffuse lobe with the cel boundary. Protect liner and iris paint.
    if(_Skin>0)
    {
        bool facial=kind==1 || kind==9;
        float weight=_Skin*(kind==0?smoothstep(.18,.45,paint.g):1);
        if(facial)
        {
            float eyes=1-smoothstep(.010,.025,abs(p.y-_Eye.y));
            weight*=smoothstep(.09,.42,paint.g)*(1-eyes);
        }
        float soft=.24+_LightControls.z*.63;
        float diffuse=.15+.55*smoothstep(-soft,.15+soft,nl)+.3*saturate(.49+.51*nl);
        if(!facial)ramp=lerp(ramp,diffuse,weight);
        float border=4*ramp*(1-ramp);
        float thin=lerp(.64,1,1-mask.b);
        float3 scatter=float3(.086,.023,.017)*_Warmth*thin*(.24+border+.27*edge);
        float velvet=.024*pow(saturate(dot(n,h)),9)+.014*edge*edge;
        extra+=weight*(scatter*paint+velvet*(facial?.34:1)*saturate(.56+.44*nl));
        lightAO=lerp(lightAO,.953+.047*mask.r,weight);
        rim*=1-.69*weight;
        specWeight*=1-.81*weight;
    }
    float3 spec=ggx(n,l,v,paint,metal,_Roughness);
    extra+=specWeight*min(spec,1.65)+metal*.19*pow(saturate(n.y*.6+.41),3);
    float3 lit=paint*lerp(_Shadow.rgb,_Key.rgb,ramp)*lightAO;
    lit=lerp(lit,paint*_Fill.rgb,_LightControls.w*(1-ramp*.66));
    lit+=(extra*lerp(.57,1,ramp)+rim*_Rim.rgb);
    // Local occlusion under the pad and a soft grazing return at the lip.
    lit*=1-i.compression.x*float3(.28,.39,.42);
    lit+=i.compression.y*(.017+.041*edge)*_Key.rgb;
    float fog=saturate(1-length(i.world-_FogBall.xyz)/_FogBall.w);
    lit=lerp(lit,_Fog.rgb,_Fx.x*fog*fog);
    return half4(lerp(paint,lit,receive),alpha);
}
#endif
