using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace Meridian
{
    public enum Gesture { Rest, Portrait, Reach, Fist, Point, Open, Dance, Crouch, Settle, Lift, Touch }
    public enum Expression { Neutral,A,I,U,E,O,Blink,Wink,Smile,Happy,Sad,Shy,Surprised }

    public sealed class Performer : MonoBehaviour
    {
        public int model;
        public float EyeHeight => model==0?1.333f:model==1?1.532f:1.499f;
        public float Depth => model==0?.239f:model==1?.16f:.141f;
        public float Clasp => model==0?1.167f:model==1?1.368f:1.329f;
        public SpringChains springs {get;private set;}
        public Transform Bone(string n)=>bones[n];
        Dictionary<string,Transform> bones;
        Vector3 neutralHips;
        float wristX,hipY;
        public PressureProfile pressure {get;private set;}
        public PadContact contact {get;private set;}
        public void Contact(Gesture pose,float dt,bool reset)
        {
            if(pose!=Gesture.Touch){contact?.Hide();return;}
            contact??=new PadContact(this,wristX,hipY);
            contact.Step(dt,reset);
        }
        void OnDestroy()=>contact?.Dispose();
        readonly Vector3[] palmAxis=new Vector3[2];
        public float WristDegrees {get;private set;}
        public float ElbowDegrees {get;private set;}
        public float RollDegrees {get;private set;}
        Dictionary<Transform,Quaternion> local,world;
        readonly List<(SkinnedMeshRenderer r,int id,string name)> morphs=new();
        readonly Dictionary<string,float> values=new();
        public int ShapeCount=>morphs.Count;
        public void Prepare()
        {
            if(bones!=null)return;
            bones=GetComponentsInChildren<Transform>(true).ToDictionary(b=>b.name);
            local=bones.Values.ToDictionary(b=>b,b=>b.localRotation);
            world=bones.Values.ToDictionary(b=>b,b=>b.rotation);
            foreach(var r in GetComponentsInChildren<SkinnedMeshRenderer>(true))
                for(int i=0;i<r.sharedMesh.blendShapeCount;i++)
                {
                    string n=r.sharedMesh.GetBlendShapeName(i).Split('.').Last();
                    morphs.Add((r,i,n));
                }
            pressure=PressureProfile.Read(model);
            wristX=-Bone("hand.L").position.x;
            hipY=Bone("upper_leg.L").position.y;
            neutralHips=Bone("hips").localPosition;
            foreach(string side in new[]{".L",".R"})
                palmAxis[side==".L"?0:1]=(Bone("middle_proximal"+side).position-Bone("hand"+side).position).normalized;
            springs=new SpringChains(transform,model,bones);
        }
        public void Face(Expression expression,float blink=0,float gazeX=0,float gazeY=0)
        {
            values.Clear();
            void Set(string key,float w=1) => values[key]=Mathf.Clamp01(w);
            void Emotion(string key,float w=1)
            {
                Set("VRM_"+key,w);
                Set("EA_"+key+"_mouth",w);
                Set("EA_"+key+"_eye",w);
                Set("EA_brow_"+key,w);
            }
            int e=(int)expression;
            float blush=0;
            if(e>0 && e<=5)
            {
                var key=new[]{"aa","ih","ou","ee","oh"}[e-1];
                Set("EA_"+key);Set("VRM_"+key);
            }
            switch(expression)
            {
                case Expression.Blink: blink=1;break;
                case Expression.Wink:
                    Set("EA_blink_R");Set("VRM_blinkRight");Set("EA_happy_mouth",.55f);
                    Set("mouthSmileLeft",.4f);Set("mouthSmileRight",.4f);break;
                case Expression.Smile:
                    Set("EA_happy_mouth",.17f);Set("mouthSmileLeft",.66f);Set("mouthSmileRight",.66f);
                    Set("EA_brow_happy",.35f);break;
                case Expression.Happy: Emotion("happy",.92f);blush=.34f;break;
                case Expression.Sad: Emotion("sad",.92f);break;
                case Expression.Shy:
                    Emotion("relaxed",.52f);Set("EA_happy_mouth",.33f);Set("Cheek",.7f);
                    gazeY=-.68f;blush=1;break;
                case Expression.Surprised: Emotion("surprised",.91f);break;
            }
            Set("EA_blink",blink);Set("VRM_blink",blink);
            Set("GazeXPlus",gazeX);Set("GazeXMinus",-gazeX);
            Set("GazeYPlus",gazeY);Set("GazeYMinus",-gazeY);
            foreach(string side in new[]{"L","R"})
            {
                // Same signed swing projection as the embedded Blender drivers.
                // The imported X axis is mirrored in Unity.
                void Fold(string key,string joint,float scale)
                {
                    var b=Bone(joint+"."+side);
                    var bind=world[b];
                    var delta=bind*(Quaternion.Inverse(local[b])*b.localRotation)*Quaternion.Inverse(bind);
                    Set(key+"_"+side,(delta.w<0?-delta.x:delta.x)*scale);
                }
                Fold("HipFold","upper_leg",-1.55f);
                Fold("KneeFold","lower_leg",1.20f);
                float lift=Mathf.Clamp01((values["HipFold_"+side]-.62f)/.38f);
                Set("BowLift_"+side,lift*lift);
            }
            foreach(var (r,i,n) in morphs)
                r.SetBlendShapeWeight(i,values.TryGetValue(n,out float value)?value*100:0);
            Shader.SetGlobalVector("_Expression",new Vector4(blush,blink,gazeX,gazeY));
        }

        void Bend(string bone,Vector3 angle)
        {
            var b=Bone(bone);
            b.rotation=Quaternion.Euler(angle)*b.rotation;
        }
        // Targets in the rest hand frame. The thumb passes in front of the
        // curled fingers, with the final joint running across the palm.
        [Serializable] class HandConfig { public HandProfile[] profiles; }
        [Serializable] class HandProfile { public float[] thumb,bend,fan; }
        HandConfig grips;
        void Grip(string side,int sign,int digit,int segment,Transform bone)
        {
            var hand=Bone("hand"+side);
            var frame=hand.rotation*Quaternion.Inverse(world[hand]);
            grips??=JsonUtility.FromJson<HandConfig>(Resources.Load<TextAsset>("Grips").text);
            var shape=grips.profiles[model];
            Vector3 target;
            if(digit==0)
            {
                int i=3*segment;
                target=new Vector3(shape.thumb[i],shape.thumb[i+1],shape.thumb[i+2]);
            }
            else
            {
                int i=3*(digit-1)+segment;
                float a=shape.bend[i]*Mathf.Deg2Rad;
                target=new Vector3(Mathf.Cos(a),-Mathf.Sin(a),shape.fan[i]);
            }
            target.x*=sign;
            Vector3 current=bone.childCount>0 ? bone.GetChild(0).position-bone.position : bone.rotation*Vector3.up;
            bone.rotation=Quaternion.FromToRotation(current,frame*target)*bone.rotation;
        }
        // Specify cumulative angles in the palm frame. Small deviations of
        // the donor joints must not add a second fan at the fingertips.
        static readonly float[,] relaxed={
            {8,15,20},{14,32,40},{19,41,52},{24,50,61},{29,57,67}};
        static readonly float[] fans={.45f,.006f,.001f,-.004f,-.012f};
        void LooseDigit(string side,int sign,int d,int j,Transform b,float curl)
        {
            var hand=Bone("hand"+side);
            var frame=hand.rotation*Quaternion.Inverse(world[hand]);
            float angle=relaxed[d,j]*curl*Mathf.Deg2Rad;
            var desired=new Vector3(sign*Mathf.Cos(angle),-Mathf.Sin(angle),fans[d]*(d==0?1-.22f*j:1));
            Vector3 current=b.childCount>0?b.GetChild(0).position-b.position:b.rotation*Vector3.up;
            b.rotation=Quaternion.FromToRotation(current,frame*desired)*b.rotation;
        }
        void Fingers(string side,int sign,Gesture action,float motionPhase)
        {
            string[] digits={"thumb","index","middle","ring","little"};
            string[] levels={"proximal","intermediate","distal"};
            for(int d=0;d<5;d++)
            {
                float curl=action switch {
                    Gesture.Fist=>1,Gesture.Point=>d==1?.025f:.95f,
                    Gesture.Open=>.04f,Gesture.Reach=>sign<0?new[]{.06f,.035f,.11f,.19f,.25f}[d]:.035f,
                    _=>.115f+.04f*d };
                float spread=action==Gesture.Open?1:action==Gesture.Reach && sign<0?.87f:.24f;
                for(int j=0;j<3;j++)
                {
                    var b=Bone(digits[d]+"_"+levels[j]+side);
                    if(action==Gesture.Touch && sign<0)
                    {
                        var palm=Bone("hand.L");
                        b.rotation=palm.rotation*Quaternion.Inverse(world[palm])*pressure.Finger(d,j)*world[b];
                        continue;
                    }
                    if(d>0 && (action==Gesture.Crouch || action==Gesture.Settle || action==Gesture.Dance))
                    {
                        float amount=action==Gesture.Crouch?(sign<0?1.01f:1.18f):.88f+.15f*Mathf.Sin(motionPhase-d*.19f);
                        LooseDigit(side,sign,d,j,b,amount);
                        continue;
                    }
                    if(action==Gesture.Fist || (action==Gesture.Point && d!=1))
                    {
                        Grip(side,sign,d,j,b);
                        continue;
                    }
                    float bend=(d>0?new[]{64f,81f,52f}[j]:new[]{36f,26f,33f}[j])*curl;
                    if(d==0 && (action==Gesture.Crouch || action==Gesture.Dance || action==Gesture.Settle))bend*=.64f;
                    float fan=j==0?new[]{23f,11f,3f,-5f,-15f}[d]*spread:0;
                    // Transform from anatomical rest axes into each bone's roll frame.
                    var rot=Quaternion.Euler(d==0 && j==0?curl*37:0,-sign*fan,-sign*bend);
                    b.localRotation*=Quaternion.Inverse(world[b])*rot*world[b];
                }
            }
        }
        void Arm(int sign,Gesture action,float time)
        {
            string side=sign<0?".L":".R";
            var upper=Bone("upper_arm"+side);
            var fore=Bone("lower_arm"+side);
            var hand=Bone("hand"+side);
            Vector3 root=upper.position;
            float a=Vector3.Distance(root,fore.position),b=Vector3.Distance(hand.position,fore.position);
            float sway=Mathf.Sin(time*(Mathf.PI/1.6f)+sign);
            var d=new Vector3(sign*.37f,-.93f,.15f);
            var pole=new Vector3(sign*.35f,-.3f,-1);
            var forward=new Vector3(sign*.33f,-1,.23f);
            var back=new Vector3(sign*.8f,.1f,.48f);
            Vector3 target=root+d.normalized*(a+b)*.96f;
            if(action==Gesture.Touch && sign<0)
            {
                pressure.Target(time,Bone("upper_leg.L").position,out target,out pole,out var palm);
                forward=palm*Vector3.left;
                back=palm*Vector3.up;
            }
            else if(action==Gesture.Reach)
            {
                if(sign>0)
                {
                    target=model==1?new Vector3(.165f,1.29f,.265f):new Vector3(.078f,Clasp-.074f,model==0?.3466f:.2362f);
                    forward=new Vector3(-.91f,.47f,-.08f);
                    pole=-forward+Vector3.forward*(model==1?1.6f:0);
                    back=new Vector3(.2f,.1f,1);
                }
                else
                {
                    target=root+new Vector3(-.213f,-.129f,.303f).normalized*(a+b)*.968f;
                    pole=new Vector3(-.7f,-1,-.35f);
                    forward=new Vector3(-.67f,.23f,.74f);
                    back=Quaternion.AngleAxis(43,forward)*new Vector3(.07f,-.94f,-.34f);
                }
            }
            else if(action==Gesture.Dance)
            {
                target=root+new Vector3(sign*(.74f+.19f*sway),-.44f+.35f*sway,.5f).normalized*(a+b)*.914f;
                forward=target-root;
            }
            else if(action==Gesture.Point||action==Gesture.Fist||action==Gesture.Open)
            {
                target=root+new Vector3(sign*.40f,.12f,.46f).normalized*(a+b)*.79f;
                forward=new Vector3(sign*.25f,.85f,.325f);
                back=new Vector3(0,0,1);
                pole=new Vector3(sign*.58f,-1,-.19f);
            }
            else if(action==Gesture.Settle)
            {
                float p=Pulse(time);
                target=root+new Vector3(sign*(.49f+.15f*p),-.81f,.35f+.46f*p).normalized*(a+b)*(.93f-.13f*p);
                pole=new Vector3(sign*.58f,-1,-.8f);
                forward=new Vector3(sign*.08f,-.62f+.40f*p,.65f+.32f*p);
                back=new Vector3(sign*.9f,.55f,.31f);
            }
            else if(action==Gesture.Crouch)
            {
                // Counterbalance the hips. Keep the near hand below the clavicle.
                bool leading=sign<0;
                target=root+new Vector3(sign*(leading?.25f:.39f),leading?-.41f:-.89f,leading?.89f:.41f).normalized*
                    ((a+b)*(leading?.88f:.85f));
                pole=new Vector3(sign*.56f,-1,-.55f);
                forward=new Vector3(-sign*.13f,leading?.34f:-.28f,1);
                back=new Vector3(sign*.92f,leading?.46f:.95f,.15f);
            }
            var axis=(target-root).normalized;
            float len=Mathf.Clamp(Vector3.Distance(target,root),Mathf.Abs(a-b)+.001f,a+b-.0001f);
            float u=(a*a-b*b+len*len)/(2*len);
            Vector3 elbow=root+axis*u+Vector3.ProjectOnPlane(pole,axis).normalized*Mathf.Sqrt(Mathf.Max(0,a*a-u*u));
            upper.rotation=Quaternion.FromToRotation(fore.position-root,elbow-root)*upper.rotation;
            fore.rotation=Quaternion.FromToRotation(hand.position-fore.position,target-fore.position)*fore.rotation;
            // Measure the wrist on the imported palm centreline. Thumb axes
            // and the local Y of the short hand bone differ between donors.
            var axisFore=(hand.position-fore.position).normalized;
            var baseFore=fore.rotation*Quaternion.Inverse(world[fore]);
            var baseUpper=upper.rotation*Quaternion.Inverse(world[upper]);
            var bisector=Bone("Elbow"+side);
            var x=forward.normalized*sign;
            var y=Vector3.ProjectOnPlane(back,x).normalized;
            var intended=Quaternion.LookRotation(Vector3.Cross(x,y),y);
            var rest=palmAxis[sign<0?0:1];
            var desired=intended*rest;
            float maxBend=(action==Gesture.Reach || action==Gesture.Touch)?42:action==Gesture.Crouch?24:31;
            var tangent=Vector3.RotateTowards(axisFore,desired,maxBend*Mathf.Deg2Rad,0);
            var align=Quaternion.FromToRotation(desired,axisFore)*intended;
            var straight=Quaternion.FromToRotation(baseFore*rest,axisFore)*baseFore;
            float twist=Vector3.SignedAngle(Vector3.ProjectOnPlane(straight*Vector3.up,axisFore),
                                           Vector3.ProjectOnPlane(align*Vector3.up,axisFore),axisFore);
            // Transfer excess roll gradually into the humerus. The elbow
            // bisector follows both segments, even during pronation.
            float share=Mathf.Clamp(twist*.43f,-62,62);
            baseUpper=Quaternion.AngleAxis(share,(elbow-root).normalized)*baseUpper;
            baseFore=Quaternion.AngleAxis(share,axisFore)*baseFore;
            upper.rotation=baseUpper*world[upper];
            fore.rotation=baseFore*world[fore];
            bisector.rotation=Quaternion.Slerp(baseUpper,baseFore,.5f)*world[bisector];
            straight=Quaternion.AngleAxis(share,axisFore)*straight;
            twist=Mathf.Clamp(twist-share,-105,105);
            for(int j=1;j<=3;j++)
            {
                var helper=Bone("ForeRoll"+j+side);
                helper.rotation=Quaternion.AngleAxis(twist*j/3,axisFore)*baseFore*world[helper];
            }
            hand.rotation=Quaternion.FromToRotation(axisFore,tangent)*
                          Quaternion.AngleAxis(twist,axisFore)*straight*world[hand];
            Fingers(side,sign,action,time*(Mathf.PI/1.6f)+sign);
            WristDegrees=Mathf.Max(WristDegrees,Vector3.Angle(axisFore,Bone("middle_proximal"+side).position-hand.position));
            ElbowDegrees=Mathf.Max(ElbowDegrees,Vector3.Angle(elbow-root,axisFore));
            RollDegrees=Mathf.Max(RollDegrees,Mathf.Abs(twist));
        }
        // Two compact knee bends followed by a completely still hold.
        // Squaring the sine gives zero velocity at both ends.
        public static float Pulse(float time)
        {
            float t=Mathf.Repeat(time,3.2f);
            float Dip(float start,float duration)
            {
                float wave=Mathf.Sin(Mathf.PI*Mathf.Clamp01((t-start)/duration));
                return wave*wave;
            }
            return Dip(.23f,.92f)+.69f*Dip(1.28f,.66f);
        }
        public void Pose(Gesture action,float time)
        {
            Prepare();
            foreach(var pair in local) pair.Key.localRotation=pair.Value;
            Bone("hips").localPosition=neutralHips;
            WristDegrees=RollDegrees=ElbowDegrees=0;
            if(action!=Gesture.Rest)
            {
                float sway=Mathf.Sin(time*2.5f);
                if(action==Gesture.Crouch)
                {
                    var hips=Bone("hips");
                    Vector3 centre=.5f*(Bone("foot.L").position+Bone("foot.R").position);
                    Bend("spine",new Vector3(19,5,1));
                    Bend("neck",new Vector3(-8,-5,-2));
                    foreach(string side in new[]{".L",".R"})
                    {
                        int s=side==".L"?-1:1;
                        Bend("upper_leg"+side,new Vector3(-54,0,9*s));
                        Bend("lower_leg"+side,new Vector3(86,0,0));
                        Bend("foot"+side,new Vector3(-32,0,-9*s));
                    }
                    hips.position+=centre-.5f*(Bone("foot.L").position+Bone("foot.R").position);
                }
                if(action==Gesture.Lift)
                {
                    Bend("upper_leg.R",new Vector3(-84,0,10));
                    Bend("lower_leg.R",new Vector3(102,0,0));
                    Bend("foot.R",new Vector3(-14,0,-8));
                }
                if(action==Gesture.Settle)
                {
                    float p=Pulse(time);
                    var hips=Bone("hips");
                    var feet=Bone("foot.L").position+Bone("foot.R").position;
                    foreach(string side in new[]{".L",".R"})
                    {
                        Bend("upper_leg"+side,new Vector3(-25*p,0,0));
                        Bend("lower_leg"+side,new Vector3(50*p,0,0));
                        Bend("foot"+side,new Vector3(-25*p,0,0));
                    }
                    hips.position+=.5f*(feet-Bone("foot.L").position-Bone("foot.R").position);
                    Bend("chest",new Vector3(8*p,0,0));
                    Bend("head",new Vector3(-5*p,12*p,0));
                }
                if(action==Gesture.Dance)
                {
                    float phase=time*(Mathf.PI/1.6f);
                    sway=Mathf.Sin(phase);
                    Bend("chest",new Vector3(3,13*sway,5*sway));
                    Bend("head",new Vector3(-3,8*sway,5*Mathf.Cos(phase)));
                    Bend("upper_leg.L",new Vector3(-23,0,8));
                    Bend("lower_leg.L",new Vector3(39,0,0));
                }
                if(action==Gesture.Reach)
                {
                    Bend("chest",new Vector3(2,12,3));
                    Bend("head",new Vector3(-8,-16,6));
                }
                if(action==Gesture.Portrait)
                {
                    Bend("chest",new Vector3(.7f*sway,4,0));
                    Bend("head",new Vector3(-2,-7+3*sway,-4));
                }
                Arm(-1,action,time);Arm(1,action,time);
            }
            var head=Bone("head");
            var rot=head.rotation*Quaternion.Inverse(world[head]);
            Shader.SetGlobalVector("_HeadForward",rot*Vector3.forward);
            Shader.SetGlobalVector("_HeadRight",rot*Vector3.left);
        }
    }
}
