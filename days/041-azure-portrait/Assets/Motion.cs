using UnityEngine;
using System;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Collections;
public partial class Four {
 [DllImport("Day39Hand")]static extern int Day39Hand([In] Color32[] pixels,int width,int height,[Out] float[] result);
 WebCamTexture webcam;
 Task<float[]> worker;
 Color32[] pixels;
 float handTime=-20,lastFrame=-20,amount;
 Vector2 hand;
 bool requestCam,wide,jawMode;
 string camHint="";
 int modeId;
 Vector4 lens;
 Vector4[] brush=new Vector4[6];
 float effect,trailClock;
 Vector2 testTip;
 bool simulate;

 float[] jawCurve=new float[150];
 string[] modes={"A   Anatomy","J   Jaw","N   Normals","P   Reveal","F   Full","H   Hand"};
 IEnumerator ToggleCamera(){
  if(requestCam)yield break;
  if(webcam){webcam.Stop();Destroy(webcam);webcam=null;handTime=-20;camHint="";yield break;}
  requestCam=true;camHint="Camera access";
  yield return Application.RequestUserAuthorization(UserAuthorization.WebCam);
  requestCam=false;
  if(!Application.HasUserAuthorization(UserAuthorization.WebCam)||WebCamTexture.devices.Length==0){camHint="Camera unavailable";yield break;}
  string device=WebCamTexture.devices[0].name;
  foreach(var dev in WebCamTexture.devices)if(dev.name.Contains("FaceTime")||dev.name.Contains("MacBook"))device=dev.name;
  webcam=new WebCamTexture(device,640,360,30);webcam.Play();
 }
 void Hands(){
  if(!webcam)return;
  float now=Time.unscaledTime;
  if(worker!=null&&worker.IsCompleted){
   if(worker.IsFaulted){camHint="Hand plugin error";worker=null;return;}
   var data=worker.Result;worker=null;
   if(data!=null)Observe(data,now);
  }
  camHint=now-handTime<.2f?(modeId==2?"Index live":"Pinch / spread"):"Show hand";
  if(worker!=null||!webcam.didUpdateThisFrame||webcam.width<32||now-lastFrame<.015f)return;
  lastFrame=now;int w=webcam.width,h=webcam.height;
  pixels=webcam.GetPixels32(pixels!=null&&pixels.Length==w*h?pixels:null);
  var buf=pixels;bool flip=!webcam.videoVerticallyMirrored;
  worker=Task.Run(()=>{
   if(flip)for(int y=0;y<h/2;y++)for(int x=0;x<w;x++){
    int i=y*w+x,j=(h-1-y)*w+x;var tmp=buf[i];buf[i]=buf[j];buf[j]=tmp;
   }
   var xy=new float[19];xy[16]=Day39Hand(buf,w,h,xy);return xy[16]>0?xy:null;
  });
 }
 Rect Button(int j)=>new Rect(Screen.width*(.19f+j*.105f),Screen.height*.835f,Screen.width*.101f,Screen.height*.049f);
 void SelectMode(int j){
  if(j==5){StartCoroutine(ToggleCamera());if(!webcam&&modeId==0)j=3;else return;}
  if(j==4){wide=!wide;return;}
  if(j==3)wide=false;
  SetDeck(false);
  jawMode=j==1;modeId=j>=2?j-1:0;eye=new Interaction();previous=lastFocus=captionIndex=-1;
 }
 void EffectInput(){
  Hands();
  if(Input.GetKeyDown(KeyCode.H))SelectMode(5);
  if(Input.GetKey(KeyCode.LeftBracket))scanRadius=Mathf.Max(.065f,scanRadius-Time.unscaledDeltaTime*.15f);
  if(Input.GetKey(KeyCode.RightBracket))scanRadius=Mathf.Min(.34f,scanRadius+Time.unscaledDeltaTime*.15f);
 }
 void ApplyFX(Vector3 center,Vector3 right,Vector3 f){
  float unit=1.75f/Mathf.Max(.2f,Vector3.Dot(center,f));
  Vector4 face=new Vector4(Vector3.Dot(center,right)*unit,Vector3.Dot(center,viewUp)*unit,.124f*unit,.169f*unit);
  foreach(var shader in new[]{mat,atlas}){
   shader.SetVector("Face",face);
   shader.SetVectorArray("Brush",brush);
   shader.SetFloat("CursorAmount",effect);
  }
  float k=clock*30;int i=(int)k%150;
  atlas.SetFloat("Jaw",Mathf.Lerp(jawCurve[i],jawCurve[(i+1)%150],k%1));
  atlas.SetFloat("JawMode",jawMode?1:0);
  mat.SetVector("Lens",lens);
  mat.SetVector("Mode",new Vector4(modeId==1?1:0,modeId==2?1:0,Time.unscaledTime,0));
 }
 void DrawFX(){
  DeckLabel();
  var style=new GUIStyle(GUI.skin.label){alignment=TextAnchor.MiddleCenter,fontSize=Mathf.RoundToInt(Screen.height*.019f)};
  for(int j=0;j<6;j++){
   bool on=deck&&j==3?false:j==5?webcam!=null:j==4?wide:j==1?jawMode:j==0?modeId==0&&!jawMode:j==modeId+1;
   var rect=Button(j);Box(rect,on?teal:new Color(.02f,.07f,.11f,.95f));
   style.normal.textColor=on?Color.black:Color.white;
   GUI.Label(rect,j==4&&modeId==2?"F   Wide":modes[j],style);
  }
  style.normal.textColor=teal;
  if(!deck&&camHint!="")GUI.Label(new Rect(Screen.width*.82f,Screen.height*.836f,Screen.width*.17f,Screen.height*.045f),camHint,style);
  if((!deck||gesture==Pose.Point)&&webcam&&(!live||modeId==2)&&Time.unscaledTime-handTime<.17f)Box(new Rect(hand.x*Screen.width-3,hand.y*Screen.height-3,6,6),gold);
 }
}
