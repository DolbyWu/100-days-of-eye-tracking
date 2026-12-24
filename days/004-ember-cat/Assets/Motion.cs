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
 bool requestCam;float effect;
 string camHint="";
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
  if(worker!=null||!webcam.didUpdateThisFrame||webcam.width<32||now-lastFrame<.033f)return;
  lastFrame=now;int w=webcam.width,h=webcam.height;
  pixels=webcam.GetPixels32(pixels!=null&&pixels.Length==w*h?pixels:null);
  var buf=pixels;bool flip=!webcam.videoVerticallyMirrored;
  worker=Task.Run(()=>{
   if(flip)for(int y=0;y<h/2;y++)for(int x=0;x<w;x++){
    int i=y*w+x,j=(h-1-y)*w+x;var tmp=buf[i];buf[i]=buf[j];buf[j]=tmp;
   }
   var xy=new float[17];xy[16]=Day39Hand(buf,w,h,xy);return xy[16]>0?xy:null;
  });
 }
 void EffectInput(){
  Hands();
  if(Input.GetKeyDown(KeyCode.H))StartCoroutine(ToggleCamera());
  if(Input.GetKey(KeyCode.LeftBracket))scanRadius=Mathf.Max(.065f,scanRadius-Time.unscaledDeltaTime*.15f);
  if(Input.GetKey(KeyCode.RightBracket))scanRadius=Mathf.Min(.34f,scanRadius+Time.unscaledDeltaTime*.15f);
 }
}
