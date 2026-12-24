using UnityEngine;
public partial class Four {
 Rect ConsoleKey=>new Rect(.075f*Screen.width,.835f*Screen.height,.105f*Screen.width,.049f*Screen.height);
 void DeckLabel(){
  var s=new GUIStyle(GUI.skin.label){fontSize=(int)(Screen.height*.019f),alignment=TextAnchor.MiddleCenter};
  Box(ConsoleKey,deck?teal:new Color(.02f,.07f,.11f,.95f));s.normal.textColor=deck?Color.black:Color.white;
  GUI.Label(ConsoleKey,"C   Console",s);
 }
 void DeckUI(){
  float w=Screen.width,h=Screen.height;
  Color dark=new Color(.012f,.032f,.06f,.91f),trackColor=new Color(.13f,.25f,.32f,.85f);
  var s=new GUIStyle(GUI.skin.label){padding=new RectOffset(),alignment=TextAnchor.MiddleLeft};
  void Txt(float x,float y,string label,Color c,float size=.018f){
   s.normal.textColor=c;s.fontSize=Mathf.RoundToInt(h*size);
   GUI.Label(new Rect(x*w,y*h,.34f*w,.045f*h),label,s);
  }
  void Meter(int j,string name,string value,float fraction,bool active){
   float y=.345f+j*.105f;
   Txt(.793f,y,name,active?teal:muted);
   Txt(.894f,y,value,Color.white);
   Box(new Rect(.793f*w,(y+.056f)*h,.151f*w,3),trackColor);
   Box(new Rect(.793f*w,(y+.056f)*h,.151f*w*Mathf.Clamp01(fraction),3),active?gold:teal);
  }
  Box(new Rect(.035f*w,.235f*h,.191f*w,.49f*h),dark);
  Txt(.052f,.262f,"GESTURE   /   DECK",teal);
  void Cue(int j,Pose p,string name,string cue){
   float y=.33f+j*.093f;bool on=p==gesture;
   if(on)Box(new Rect(.043f*w,y*h,3,h*.071f),gold);
   Txt(.054f,y,name,on?gold:Color.white,.022f);
   Txt(.054f,y+.033f,cue,muted,.017f);
  }
  Cue(0,Pose.Wave,"Orbit","Swipe L / R or up / down");
  Cue(1,Pose.Smoke,"Dissolve","Spread or close palms");
  Cue(2,Pose.Zoom,"Zoom","Pinch both, change span");
  Cue(3,Pose.Point,"Reveal","Point with one finger");
  Box(new Rect(.774f*w,.235f*h,.19f*w,.49f*h),dark);
  Txt(.793f,.262f,"LIVE   /   CONTROLS",teal);
  float degrees=Mathf.Repeat((.16f-yaw)*Mathf.Rad2Deg,360);
  Meter(0,"ORBIT",(Mathf.RoundToInt(degrees)%360)+"°",degrees/360,gesture==Pose.Wave);
  Meter(1,ember?"EMBER  B":"SMOKE  B",Mathf.RoundToInt(vapor*100)+"%",vapor,gesture==Pose.Smoke);
  Meter(2,"ZOOM",(1.045f/distance).ToString("0.00")+"x",Mathf.InverseLerp(1.44f,.52f,distance),gesture==Pose.Zoom);
  Txt(.793f,.66f,gesture==Pose.Wave?(returning?"RETURN  /  LOCKED":"READY  /  "+Mathf.RoundToInt(pitch)+"°"):gesture==Pose.Pair?(clutch?"ZOOM LOCKED":"HOLD POSE"):vapor>.98f?"CLOSE TO RETURN":gesture==Pose.Idle?"STANDBY":"TRACKING",gold,.017f);
 }
}
