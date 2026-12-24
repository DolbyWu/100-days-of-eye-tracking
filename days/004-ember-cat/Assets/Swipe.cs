using UnityEngine;
public partial class Four {
 Vector3 viewUp=Vector3.up;
 float pitch,tiltGoal,tiltSpeed;
 bool returning;
 readonly string[] looks={"NATURAL","ALPHA","DEPTH","NORMALS","POINTS","MOTION","CONTOUR"};
 int look;
 float lastRoll,rollTravel,orbitGain=1;
 Vector2 pinchOrigin;
 float startYaw,startTilt;
 void ClearSwipe(){open=grab=false;rollTravel=0;}
 void Wrist(float[] data,int j,bool fresh){
  if(fresh)ClearSwipe();
  float gap=data[j+1],roll=data[j];
  if(gap>=0&&gap<(grab?.44f:.27f)){
   if(!grab){
    pinchOrigin=rightPalm;startYaw=turnGoal;startTilt=tiltGoal;
   }
   grab=true;open=false;gesture=Pose.Zoom;
   Vector2 delta=rightPalm-pinchOrigin;
   turnGoal=startYaw-delta.x*orbitGain*2*Mathf.PI;
   tiltGoal=Mathf.Clamp(startTilt-delta.y*orbitGain*195,-80,80);
   return;
  }
  grab=false;
  if(data[j+5]<2||data[j+6]<.5f||gap<.55f){
   open=false;gesture=Pose.Idle;return;
  }
  gesture=Pose.Wave;
  if(!open){open=true;lastRoll=roll;rollTravel=0;return;}
  float deltaRoll=Mathf.DeltaAngle(lastRoll,roll);
  lastRoll=roll;
  if(Mathf.Abs(deltaRoll)>45){rollTravel=0;return;}
  rollTravel+=deltaRoll;
  while(Mathf.Abs(rollTravel)>=15){
   int direction=rollTravel>0?1:-1;
   look=(look+direction+looks.Length)%looks.Length;
   rollTravel-=15*direction;
  }
 }
}
