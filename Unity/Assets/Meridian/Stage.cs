using UnityEngine;

namespace Meridian
{
    public enum Framing { Beauty, Full, Eyes, Hair, Gem, Fabric, Orbital, Hand, Contact, Motion, Pressure }

    public sealed class Stage : MonoBehaviour
    {
        public Performer actor;
        public Camera lens;
        public LightRig[] lights;
        public Weather weather=Weather.Orbit;
        public Gesture gesture=Gesture.Reach;
        public Expression expression=Expression.Smile;
        public Framing framing=Framing.Orbital;
        public bool play=true,cycle=true;
        public float wind=14;
        [Range(-1,1)]public float gazeX,gazeY;
        public float time;
        Gesture? previousGesture;
        void OnEnable()
        {
            if(actor) actor.Prepare();
        }
        void Update()
        {
            if(Application.isBatchMode)return;
            for(int i=0;i<3;i++)
                if(Input.GetKeyDown((KeyCode)((int)KeyCode.Alpha1+i)))
                    UnityEngine.SceneManagement.SceneManager.LoadScene(i);
            if(Input.GetKeyDown(KeyCode.Space)) cycle=!cycle;
            if(Input.GetKeyDown(KeyCode.L))
            {
                cycle=false;
                weather=(Weather)(((int)weather+1)%lights.Length);
            }
            if(Input.GetKeyDown(KeyCode.P))
            {
                cycle=false;
                gesture=(Gesture)(((int)gesture+1)%System.Enum.GetValues(typeof(Gesture)).Length);
                framing=gesture==Gesture.Touch?Framing.Pressure:gesture==Gesture.Reach?Framing.Orbital:Framing.Full;
            }
            if(Input.GetKeyDown(KeyCode.E))
            {
                cycle=false;
                gesture=Gesture.Rest;
                framing=Framing.Contact;
                expression=(Expression)(((int)expression+1)%System.Enum.GetValues(typeof(Expression)).Length);
            }
            if(Input.GetKeyDown(KeyCode.F))
            {
                cycle=false;
                framing=(Framing)(((int)framing+1)%System.Enum.GetValues(typeof(Framing)).Length);
            }
        }
        void LateUpdate()
        {
            if(!play || !actor)return;
            time+=Time.deltaTime;
            if(cycle)
            {
                int shot=(int)(time/6)%8;
                weather=new[]{Weather.Orbit,Weather.Horizon,Weather.Rain,Weather.Sky,Weather.Sunset,Weather.Studio,Weather.Horizon,Weather.Studio}[shot];
                framing=shot==0?Framing.Orbital:shot==5?Framing.Full:shot>=6?Framing.Motion:Framing.Beauty;
                gesture=shot==0?Gesture.Reach:shot==6?Gesture.Dance:shot==7?Gesture.Settle:Gesture.Portrait;
                expression=shot==2?Expression.Neutral:Expression.Smile;
            }
            float blink=Mathf.Clamp01(1-Mathf.Abs(Mathf.Repeat(time,3.8f)-3.47f)/.095f);
            Sample(time,Time.deltaTime,blink);
        }
        public void Sample(float t,float dt,float blink=0)
        {
            actor.Prepare();
            actor.Pose(gesture,t);
            actor.Face(expression,blink,gazeX,gazeY);
            bool reset=dt<=0 || gesture!=previousGesture || dt>.12f;
            if(reset)actor.springs.Reset();
            if(dt>0)actor.springs.Step(dt,t,gesture==Gesture.Touch?0:wind);
            actor.Contact(gesture,dt,reset);
            previousGesture=gesture;
            lights[(int)weather].Apply(t);
            Compose(0,t);
        }
        public void Compose(float orbit,float t=0)
        {
            float y=actor.EyeHeight,z=actor.Depth;
            float h=actor.model==0?.68f:.63f,dist=1.54f,yaw=-9+orbit,elev=3,roll=0;
            var target=new Vector3(0,y-.041f,z);
            bool ortho=false;
            switch(framing)
            {
                case Framing.Full:
                    h=1.94f;dist=4;target=new Vector3(0,.85f,.05f);yaw=orbit;elev=1;
                    if(gesture==Gesture.Crouch){target.y=.775f;h=1.72f;}
                    break;
                case Framing.Eyes: h=.112f;dist=.86f;target.y=y+.001f;yaw=orbit;elev=0;break;
                case Framing.Hair: h=.417f;dist=1.04f;target.y=y+.049f;yaw=orbit+9;break;
                case Framing.Gem: h=.164f;dist=.813f;target.y=actor.Clasp;target.z=actor.model==0?.286f:.155f;yaw=orbit+14;elev=6;break;
                case Framing.Fabric:
                    h=.918f;dist=2.1f;target.y=actor.Clasp-.31f;target.z=.107f;yaw=orbit+14;
                    if(gesture==Gesture.Crouch||gesture==Gesture.Settle)
                    {
                        h=1.14f;dist=2.8f;
                        if(gesture==Gesture.Settle)target.y+=.145f;
                    }
                    break;
                case Framing.Orbital:
                    target=new Vector3(-.092f,y-(actor.model==0?.17f:.177f),z-.025f);
                    h=.887f;dist=1.38f;yaw=-17+orbit;elev=12;roll=-28;break;
                case Framing.Hand:
                    target=actor.Bone("middle_proximal.L").position;
                    h=.315f;dist=.79f;yaw=orbit-17;elev=3;break;
                case Framing.Contact:
                    target=new Vector3(0,y-.023f,z);
                    h=.249f;ortho=true;yaw=orbit;elev=0;break;
                case Framing.Pressure:
                    var p=actor.pressure;
                    target=actor.Bone("upper_leg.L").position+p.Normal*(actor.model==0?.089f:.112f);
                    target.y=p.height*.001f-(actor.model==0?.091f:.11f);
                    var direction=p.View+p.Normal*(.32f+.09f*Mathf.Sin(2*Mathf.PI*t/2.4f))+Vector3.up*.065f;
                    lens.orthographic=true;
                    lens.orthographicSize=.147f;
                    lens.transform.position=target+direction*2;
                    lens.transform.LookAt(target);
                    return;
                case Framing.Motion:
                    target=new Vector3(0,y-.31f,.13f);h=1.31f;dist=3.2f;yaw=orbit+12;break;
            }
            lens.orthographic=ortho;
            lens.orthographicSize=h*.5f;
            lens.fieldOfView=Mathf.Rad2Deg*2*Mathf.Atan(h/(dist*2));
            var rotation=Quaternion.Euler(elev,180+yaw,0)*Quaternion.AngleAxis(roll,Vector3.forward);
            lens.transform.SetPositionAndRotation(target-rotation*Vector3.forward*dist,rotation);
        }
    }
}
