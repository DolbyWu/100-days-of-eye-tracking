using UnityEngine;
using System.Net;
using System.Net.Sockets;
using System;
using System.IO;
public partial class Four {
 Interaction eye=new Interaction();
 UdpClient socket;
 Texture2D tags;bool marking=true;
 float received=-10;
 bool live=>Time.unscaledTime-received<.4f;
 void Prepare(){
  tags=Resources.Load<Texture2D>("markers");
  if(!bench)try{socket=new UdpClient(new IPEndPoint(IPAddress.Loopback,9039));}catch(SocketException e){Debug.LogWarning(e.Message);}
 }
 void Sense(){
  if(Input.GetKeyDown(KeyCode.T))marking=!marking;
  if(Input.GetKeyDown(KeyCode.R)||Input.GetKeyDown(KeyCode.Escape))eye=new Interaction();
  float now=Time.unscaledTime;
  for(int i=0;socket!=null&&i<64&&socket.Available>0;i++){
   IPEndPoint ep=null;
   if(eye.Packet(socket.Receive(ref ep),now))received=now;
  }
  EffectInput();
 }
 void OnGUI(){
  if(Event.current.type!=EventType.Repaint)return;
  float w=Screen.width,h=Screen.height;
  var font=new GUIStyle(GUI.skin.label){wordWrap=true,padding=new RectOffset(0,0,0,0)};
  void Label(float x,float y,float width,float size,string content,Color c){
   font.fontSize=Mathf.RoundToInt(h*size);font.normal.textColor=c;
   GUI.Label(new Rect(x*w,y*h,width*w,h*.34f),content,font);
  }
  Color amber=new Color(1,.72f,.32f);
  string mode=bench?"SIMULATION":!live?"NEON   /   WAITING":!eye.Mapped?"NEON   /   FIND TAGS":"NEON   /   X-RAY";
  Label(.13f,.055f,.5f,.021f,"EMBER CAT      "+mode,amber);
  Label(.54f,.055f,.35f,.018f,looks[look]+"     /     "+(grab?"ORBIT":open?"DIAL":"HOLD")+"     "+orbitGain.ToString("0.00")+"x     "+(webcam?status:"CAM OFF"),amber);
  Label(.13f,.92f,.74f,.016f,"LEFT   Lift       RIGHT   Roll 15° / Pinch + drag       - / +   Speed       GAZE   X-ray       R   Reset",new Color(.85f,.72f,.61f));
  if(marking&&tags)GUI.DrawTexture(new Rect(0,0,w,h),tags,ScaleMode.StretchToFill,true);
 }
}
