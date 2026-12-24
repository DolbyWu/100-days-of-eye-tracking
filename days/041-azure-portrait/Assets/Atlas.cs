using UnityEngine;
using System.Net;
using System.Net.Sockets;
using System;
using System.IO;
public partial class Four {
 Interaction eye=new Interaction();
 UdpClient socket;
 Vector3[] track=new Vector3[600];
 Material atlas;ComputeBuffer points;
 Texture2D tags;bool marking=true;
 Vector2 pointer;
 float received=-10,reveal;int current=0,hover=-1;
 bool live=>Time.unscaledTime-received<.4f;
 string[] names={"Cortex","Vision","Hearing"};
 string[] facts={
 "Beneath the skull, the folded surface of the cerebral cortex spans both hemispheres.",
 "Signals from the retina travel through the optic nerve. Some fibers cross at the optic chiasm.",
 "The cochlea translates vibration into nerve signals. The cochlear nerve carries them to the brainstem."
 };
 Vector3[] targets=new Vector3[5];
 Vector2[] anchors=new Vector2[5];
 int[] areas={0,1,1,2,2};
 void Prepare(){
  var d=Resources.Load<TextAsset>("Atlas").bytes;
  var cloud=new Vector4[d.Length/16];
  using(var b=new BinaryReader(new MemoryStream(d)))
   for(int i=0;i<cloud.Length;i++)cloud[i]=new Vector4(b.ReadSingle(),b.ReadSingle(),b.ReadSingle(),b.ReadSingle());
  points=new ComputeBuffer(cloud.Length,16);points.SetData(cloud);
  atlas=new Material(Resources.Load<Shader>("Atlas"));atlas.SetBuffer("Points",points);
  using(var b=new BinaryReader(new MemoryStream(Resources.Load<TextAsset>("Track").bytes)))
   for(int i=0;i<track.Length;i++)track[i]=new Vector3(b.ReadSingle(),b.ReadSingle(),b.ReadSingle());
  tags=Resources.Load<Texture2D>("markers");
  if(!bench)try{socket=new UdpClient(new IPEndPoint(IPAddress.Loopback,9039));}catch(SocketException e){Debug.LogWarning(e.Message);}
 }
 Vector3 Feature(int j){
  float k=clock*30;int i=(int)k%150;
  return Vector3.Lerp(track[i*4+j],track[((i+1)%150)*4+j],k%1);
 }
 int Active=>eye.Pinned>=0?eye.Pinned:eye.Zone;
 Rect Tab(int i)=>new Rect(Screen.width*.052f,Screen.height*(.34f+.097f*i),Screen.width*.165f,Screen.height*.074f);
 void Sense(){
  if(Input.GetKeyDown(KeyCode.T))marking=!marking;
  if(Input.GetKeyDown(KeyCode.R)||Input.GetKeyDown(KeyCode.Escape))eye=new Interaction();
  float now=Time.unscaledTime;
  for(int i=0;socket!=null&&i<64&&socket.Available>0;i++){
   IPEndPoint ep=null;
   if(eye.Packet(socket.Receive(ref ep),now))received=now;
  }
  pointer=live?new Vector2(eye.X*Screen.width,eye.Y*Screen.height):new Vector2(Input.mousePosition.x,Screen.height-Input.mousePosition.y);
  hover=-1;float best=Screen.height*.082f/distance;
  if(!Input.GetMouseButton(0)&&(!live||eye.Mapped)){
   for(int i=0;i<5;i++){
    float d=Vector2.Distance(pointer,anchors[i]);
    if(d<best){best=d;hover=areas[i];}
   }
   for(int i=0;i<3;i++)if(Tab(i).Contains(pointer))hover=i;
  }
  EffectInput();
  if(modeId!=0 || jawMode)hover=-1;
  if(bench)hover=demoZone;
  eye.Point(hover,Mathf.Min(.08f,Time.unscaledDeltaTime),now);
  for(int i=0;i<3;i++)if(Input.GetKeyDown((KeyCode)((int)KeyCode.Alpha1+i)))eye.Pinned=i;
  if(Input.GetKeyDown(KeyCode.Return))eye.Pinned=eye.Pinned>=0?-1:eye.Zone;
  if(Active>=0)current=Active;
  if(jawMode)current=0;
  Captions();
  reveal=Mathf.MoveTowards(reveal,jawMode||Active>=0?1:0,Time.unscaledDeltaTime*2.6f);
 }
 int demoZone;
 void Align(Vector3 f,Vector3 right,Vector3 origin){
  var left=Feature(0);var other=Feature(1);var eyes=(left+other)*.5f;
  var side=(other-left).normalized;
  var front=Vector3.Cross(side,(eyes-Feature(3)).normalized).normalized;
  var up=Vector3.Cross(front,side).normalized;
  var center=eyes+up*.014f-front*.088f;
  targets[0]=eyes+up*.068f;targets[1]=left;targets[2]=other;
  targets[3]=center-side*.105f-up*.03f;targets[4]=center+side*.105f-up*.03f;
  for(int i=0;i<5;i++){
   var p=targets[i]-origin;
   anchors[i]=new Vector2(Screen.width*.5f,Screen.height*.5f)+new Vector2(Vector3.Dot(p,right),-Vector3.Dot(p,viewUp))*(Screen.height*1.75f/Vector3.Dot(p,f));
  }
  ApplyFX(center-origin,right,f);
  brush[0]=new Vector4(focus.x,focus.y,scanRadius,1);
  atlas.SetVectorArray("Brush",brush);atlas.SetFloat("Reveal",0);
  atlas.SetVector("Scan",brush[0]);
  mat.SetVector("Center",center);mat.SetFloat("Reveal",reveal);
  atlas.SetVector("Center",center);atlas.SetVector("Origin",origin);atlas.SetVector("Forward",f);atlas.SetVector("Right",right);
  atlas.SetVector("Side",side);atlas.SetVector("Up",up);atlas.SetVector("Front",front);
  atlas.SetFloat("Reveal",0);atlas.SetFloat("Zone",0);atlas.SetFloat("TimeNow",Time.unscaledTime);
 }
 static Color teal=new Color(.38f,1,.85f),gold=new Color(1,.79f,.41f),muted=new Color(.68f,.77f,.84f);
 void Box(Rect rect,Color c){GUI.color=c;GUI.DrawTexture(rect,Texture2D.whiteTexture);GUI.color=Color.white;}
 void OnGUI(){
  if(Event.current.type!=EventType.Repaint)return;
  float w=Screen.width,h=Screen.height;
  var font=new GUIStyle(GUI.skin.label){wordWrap=true,padding=new RectOffset(0,0,0,0)};
  void Label(float x,float y,float width,float size,string content,Color c){
   font.fontSize=Mathf.RoundToInt(h*size);font.normal.textColor=c;
   GUI.Label(new Rect(x*w,y*h,width*w,h*.34f),content,font);
  }
  Color amber=new Color(.56f,.81f,1f);
  string mode=bench?"SIMULATION":!live?"NEON   /   WAITING":!eye.Mapped?"NEON   /   FIND TAGS":"NEON   /   X-RAY";
  Label(.13f,.055f,.5f,.021f,"4D   /   PORTRAIT      "+mode,amber);
  Label(.54f,.055f,.35f,.018f,looks[look]+"     /     "+(grab?"ORBIT":open?"DIAL":"HOLD")+"     "+"Z "+(1.045f/distance).ToString("0.00")+"x    S "+orbitGain.ToString("0.00")+"    "+(webcam?status:"CAM OFF"),amber);
  Label(.13f,.92f,.74f,.016f,"LEFT   Lift       RIGHT   Roll 15° / Pinch: drag + near/far       - / +   Speed       GAZE   X-ray       R   Reset",new Color(.65f,.78f,.95f));
  if(marking&&tags)GUI.DrawTexture(new Rect(0,0,w,h),tags,ScaleMode.StretchToFill,true);
 }
}
