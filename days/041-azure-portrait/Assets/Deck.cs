using UnityEngine;
public partial class Four {
 bool deck=true;
 enum Pose {Idle,Point,Wave,Smoke,Zoom,Pair}
 Pose gesture;
 bool ember=true; float flashTime=-10;
 float vapor,targetVapor,targetDistance=1.045f,spin,spanStart,zoomStart,pairTime=-5,sampleTime=-5,turnGoal=.16f;
 int sampleCount;

 bool open,grab,clutch;
 float releaseSpan;
 float leftTime=-10;
 Vector2 palm,follow,rightPalm;
 bool hasLeft;
 float openness;
 void Observe(float[] data,float now){
  if(!deck)return;
  int count=(int)data[16],left=-1,right=-1;
  float SideScore(int j){
   Vector2 p=new Vector2(data[j+3],data[j+4]);
   float side=data[j+7];
   if(now-leftTime<.21f&&Vector2.Distance(p,palm)<.14f)side-=1.2f;
   if(now-sampleTime<.21f&&Vector2.Distance(p,rightPalm)<.14f)side+=1.2f;
   return side+.35f*(p.x-.5f);
  }
  if(count==2){left=SideScore(0)<SideScore(8)?0:8;right=8-left;}
  else if(count==1){if(SideScore(0)<0)left=0;else right=0;}
  if(left>=0){
   var current=new Vector2(data[left+3],data[left+4]);
   palm=now-leftTime>.22f?current:Vector2.Lerp(palm,current,.66f);
   leftTime=now;hasLeft=true;
   openness=Mathf.SmoothStep(0,1,Mathf.InverseLerp(.09f,.86f,data[left+2]));
   targetVapor=.69f*openness;
  }
  if(right>=0){
   bool fresh=now-sampleTime>.2f;
   sampleTime=now;
   rightPalm=new Vector2(data[right+3],data[right+4]);
   Wrist(data,right,fresh);
  }else if(left>=0){gesture=Pose.Smoke;ClearSwipe();}
 }
 void SetDeck(bool state){
  ClearSwipe();deck=state;gesture=Pose.Idle;open=grab=clutch=false;turnGoal=yaw;targetDistance=distance;
  targetVapor=openness=0;hasLeft=false;leftTime=handTime=sampleTime=pairTime=-5;
 }
 void TickDeck(){
  float dt=Mathf.Min(.08f,Time.unscaledDeltaTime);
  if(Input.GetKeyDown(KeyCode.Minus))orbitGain=Mathf.Max(.25f,orbitGain-.25f);
  if(Input.GetKeyDown(KeyCode.Equals))orbitGain=Mathf.Min(2.5f,orbitGain+.25f);
  if(Input.GetKeyDown(KeyCode.B))ember=!ember;
  if(Input.GetKeyDown(KeyCode.G))flashTime=Time.unscaledTime;
  if(Input.GetKeyDown(KeyCode.C)){SelectMode(3);SetDeck(true);}
  if(Input.GetKeyDown(KeyCode.R)){SelectMode(3);SetDeck(true);targetDistance=1.045f;turnGoal=.16f;look=0;spin=pitch=tiltSpeed=tiltGoal=0;}
  if(Time.unscaledTime-sampleTime>.2f&&!bench){gesture=Pose.Idle;open=grab=clutch=false;}
  if(deck){
   if(Input.GetKey(KeyCode.UpArrow))targetVapor=Mathf.Min(1,targetVapor+dt*.72f);
   if(Input.GetKey(KeyCode.DownArrow))targetVapor=Mathf.Max(0,targetVapor-dt*.72f);
   if(Input.GetMouseButton(0))turnGoal+=Input.GetAxis("Mouse X")*.055f;
   targetDistance=Mathf.Clamp(targetDistance-Input.mouseScrollDelta.y*.028f,.56f,1.7f);
   pitch=Mathf.SmoothDamp(pitch,tiltGoal,ref tiltSpeed,.027f);
   yaw=Mathf.SmoothDamp(yaw,turnGoal,ref spin,.027f);
   if(Mathf.Abs(yaw-turnGoal)<.0003f){yaw=turnGoal;spin=0;}
   distance=Mathf.Lerp(distance,targetDistance,1-Mathf.Exp(-dt*17));
  }
  if(hasLeft&&Time.unscaledTime-leftTime>.28f){
   hasLeft=false;targetVapor=openness=0;
  }
  if(hasLeft){
   var desired=new Vector2(Mathf.Clamp((palm.x-.5f)*Screen.width/Screen.height,-.46f,.46f),Mathf.Clamp(.5f-palm.y,-.195f,.195f));
   follow=Vector2.Lerp(follow,desired,1-Mathf.Exp(-dt*25));
  }
  vapor=Mathf.MoveTowards(vapor,targetVapor,dt*(targetVapor>vapor?.72f:1.05f));
 }
 void SmokeUniforms(Vector3 right){
  Vector3 offset=(right*follow.x+viewUp*follow.y)*(distance/1.75f);
  mat.SetFloat("Look",look);mat.SetFloat("EyeRange",distance);gpu.SetFloat("EyeRange",distance);
  gpu.SetVector("Palm",offset);mat.SetVector("Palm",offset);
  gpu.SetFloat("Ember",ember?1:0);mat.SetFloat("Ember",ember?1:0);
  float age=Time.unscaledTime-flashTime;
  mat.SetFloat("Flare",Mathf.Min(1,age*9)*Mathf.Exp(-2.3f*Mathf.Max(0,age-.11f)));
  gpu.SetFloat("Dissolve",vapor);mat.SetFloat("Dissolve",vapor);
  gpu.SetFloat("Wind",Time.unscaledTime);mat.SetFloat("Wind",Time.unscaledTime);
 }
}
