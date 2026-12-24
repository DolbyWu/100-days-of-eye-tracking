using UnityEngine;
public partial class Four {
 float scanRadius=.174f;
 Vector2 focus,injected;
 bool eyeTest;
 void ReadGaze(){
  float dt=Mathf.Min(.06f,Time.unscaledDeltaTime);
  bool ok=bench?eyeTest:live&&eye.Mapped;
  if(ok){
   Vector2 uv=bench?injected:new Vector2(eye.X,eye.Y);
   Vector2 point=new Vector2((uv.x-.5f)*Screen.width/Screen.height,.5f-uv.y);
   focus=effect<.01f||Vector2.Distance(focus,point)>.15f?point:Vector2.Lerp(focus,point,1-Mathf.Exp(-dt*33));
  }
  effect=Mathf.MoveTowards(effect,ok?1:0,dt*(ok?10:6));
 }
 System.Collections.IEnumerator TestEyes(){
  hold=true;turnGoal=yaw=.16f;pitch=tiltGoal=spin=tiltSpeed=0;distance=targetDistance=1.045f;
  clock=1.7f;hasLeft=false;follow=new Vector2(-.16f,0);
  for(int j=0;j<8;j++){
   targetVapor=new float[]{0,0,.17f,.29f,.43f,.56f,.69f,0}[j];
   injected=j==1?new Vector2(.485f,.285f):new Vector2(.485f,.51f);
   eyeTest=j==1||j==7;
   yield return new WaitForSeconds(1.25f);yield return new WaitForEndOfFrame();
   if(eyeTest!=(effect>.95f))throw new System.Exception("Gaze gate "+j);
   var img=new Texture2D(Screen.width,Screen.height,TextureFormat.RGB24,false);
   img.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);img.Apply();
   System.IO.File.WriteAllBytes("/tmp/portrait-"+j+".png",img.EncodeToPNG());Destroy(img);
   Debug.Log("Portrait case "+j+" "+status);
  }
 }
}
