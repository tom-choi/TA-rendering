#ifndef MERIDIAN_SKY
#define MERIDIAN_SKY
int _Weather;
float _Clock;
float4 _Fx;
struct Out {float4 pos:SV_POSITION;float2 uv:TEXCOORD0;};
Out fullscreen(uint id:SV_VertexID)
{
    Out o;
    o.uv=float2((id<<1)&2,id&2);
    o.pos=float4(o.uv*2-1,0,1);
    if (_ProjectionParams.x<0) o.uv.y=1-o.uv.y;
    return o;
}
float hash(float2 x)
{
    float3 p=frac(x.xyx*float3(.1031,.103,.0973));
    p+=dot(p,p.yzx+33.33);
    return frac((p.x+p.y)*p.z);
}
float2 pairHash(float2 x){return float2(hash(x),hash(x+13.27));}
float curve(float d,float w){return 1-smoothstep(w,w+1.3/_ScreenParams.y,abs(d));}
float2 spin(float2 p,float a){return mul(float2x2(cos(a),-sin(a),sin(a),cos(a)),p);}
float noise(float2 p)
{
    float2 i=floor(p),f=frac(p);
    f=f*f*(3-2*f);
    return lerp(lerp(hash(i),hash(i+float2(1,0)),f.x),lerp(hash(i+float2(0,1)),hash(i+1),f.x),f.y);
}
float fbm(float2 p)
{
    float a=.51,f=0;
    [unroll] for(int i=0;i<6;i++)
    {
        f+=a*noise(p);
        p=mul(float2x2(1.76,-1.12,1.12,1.76),p)+3.71;
        a*=.51;
    }
    return f;
}
float3 spark(float2 p,float frequency,float time,float fraction,float size)
{
    p*=frequency;
    float2 i=floor(p),q=frac(p)-.14-.72*pairHash(i);
    float h=hash(i+5.1);
    float a=length(q)/size;
    float light=exp(-a*a)+.094*exp(-a*.24);
    float t=h*170;
    float2 s=abs(q)/size;
    light+=.81*saturate(1-s.x*.19-s.y*.24-s.x*s.y*3.2)*step(.91,h);
    float3 colour=lerp(float3(.42,.67,1),float3(1,.87,.79),hash(i-4.2));
    return colour*step(1-fraction,h)*(.72+.28*sin(t+time*1.65))*light;
}
float2 coordinates(Out i)
{
    return (i.uv-.5)*float2(_ScreenParams.x/_ScreenParams.y,1);
}
#endif
