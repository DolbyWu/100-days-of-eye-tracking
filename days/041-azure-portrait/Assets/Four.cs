using UnityEngine;
using System;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Collections;
using System.Collections.Generic;
public partial class Four:MonoBehaviour {
 ComputeShader gpu; Material mat;
 ComputeBuffer v,bounds,counts,args,active,order;
 int n;float clock,yaw=0.16f,distance=1.045f;bool hold,bench;
 string status=""; float then; int frames;
 string Line(Stream s){
  var b=new StringBuilder();
  for(int i=0;i<100000;i++){int c=s.ReadByte();if(c<0)break;if(c==10)return b.ToString().Trim();b.Append((char)c);}
  throw new InvalidDataException();
 }
 void Start(){
  Application.targetFrameRate=120;QualitySettings.vSyncCount=0;
  bench=Array.IndexOf(Environment.GetCommandLineArgs(),"-test4")>=0;
  Application.runInBackground=bench;
  Debug.Log("GPU "+SystemInfo.graphicsDeviceName+" "+SystemInfo.graphicsDeviceType);
  using(var zip=ZipFile.OpenRead(Path.Combine(Application.streamingAssetsPath,"4sj_headshot.4dv")))
  using(var s=zip.GetEntry("00.c.ply").Open()){
   int chunks=0;
   for(;;){var l=Line(s);if(l=="end_header")break;
    if(l.StartsWith("element chunk "))chunks=int.Parse(l.Split(' ')[2]);
    if(l.StartsWith("element vertex "))n=int.Parse(l.Split(' ')[2]);}
   if(n!=4978844||chunks!=19449)throw new InvalidDataException("Unexpected clip format");
   var reader=new BinaryReader(s);
   var ranges=new float[chunks*28];
   Buffer.BlockCopy(reader.ReadBytes(ranges.Length*4),0,ranges,0,ranges.Length*4);
   bounds=new ComputeBuffer(ranges.Length,4);bounds.SetData(ranges);
   var raw=new uint[n*6];Buffer.BlockCopy(reader.ReadBytes(n*24),0,raw,0,n*24);
   v=new ComputeBuffer(n,24);v.SetData(raw);
  }
  counts=new ComputeBuffer(4096,4);args=new ComputeBuffer(4,4,ComputeBufferType.IndirectArguments);
  active=new ComputeBuffer(n,8);order=new ComputeBuffer(n,4);
  gpu=Resources.Load<ComputeShader>("Project4");
  mat=new Material(Resources.Load<Shader>("View4"));
  mat.SetBuffer("V",v);mat.SetBuffer("Bounds",bounds);mat.SetBuffer("Order",order);
  gpu.SetInt("N",n);
  for(int i=0;i<4;i++){
   gpu.SetBuffer(i,"Counts",counts);
   if(i!=2)gpu.SetBuffer(i,"Args",args);
   if(i==1||i==3)gpu.SetBuffer(i,"Active",active);
  }
  gpu.SetBuffer(1,"V",v);gpu.SetBuffer(1,"Bounds",bounds);gpu.SetBuffer(3,"Order",order);
  then=Time.realtimeSinceStartup;Debug.Log("Ready "+n);
  Buffer.BlockCopy(Resources.Load<TextAsset>("Jaw").bytes,0,jawCurve,0,600);
  Prepare();SelectMode(3);SetDeck(true);if(!bench){StartCoroutine(ToggleCamera());targetVapor=0;}
  if(bench)StartCoroutine(Test());
 }
 IEnumerator Test(){
  demoZone=-1;clock=1.7f;hold=true;
  for(int j=0;j<7;j++){
   bool both=j==1||j==4||j==5;
   int li=j==4?8:0,ri=j==4?0:8;
   var d=new float[19];d[16]=both?2:1;
   d[li+7]=-1;d[li+2]=new float[]{0,0,.63f,1,1,.53f,0}[j];
   d[li+3]=j==4?.69f:.28f;d[li+4]=j==4?.37f:.54f;
   d[ri+7]=1;d[ri]=.48f;d[ri+1]=.45f;d[ri+3]=.71f;d[ri+4]=.69f;d[ri+6]=1;
   float until=Time.unscaledTime+1.05f;
   while(Time.unscaledTime<until){Observe(d,Time.unscaledTime);yield return null;}
   yield return new WaitForEndOfFrame();
   if(effect>.01f||Mathf.Abs(vapor-targetVapor)>.01f||Mathf.Abs(turnGoal-.16f)>.001f)throw new Exception("Dual hand test "+j);
   var frame=new Texture2D(Screen.width,Screen.height,TextureFormat.RGB24,false);
   frame.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);frame.Apply();
   File.WriteAllBytes("/tmp/portrait-hand-"+j+".png",frame.EncodeToPNG());Destroy(frame);
  }
  var dials=new float[19];dials[16]=1;dials[7]=1;dials[1]=1;dials[3]=.7f;dials[4]=.45f;dials[5]=3;dials[6]=1;
  float stamp=Time.unscaledTime+1;
  void Sample(){Observe(dials,stamp+=.04f);}
  clock=2.65f;
  for(int i=0;i<looks.Length;i++){
   dials[0]=i*15;Sample();
   if(look!=i||Mathf.Abs(turnGoal-.16f)>.001f)throw new Exception("Dial "+i);
   yield return new WaitForSeconds(.28f);yield return new WaitForEndOfFrame();
   var shot=new Texture2D(Screen.width,Screen.height,TextureFormat.RGB24,false);
   shot.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);shot.Apply();
   File.WriteAllBytes("/tmp/portrait-mode-"+i+".png",shot.EncodeToPNG());Destroy(shot);
  }
  for(int i=5;i>=0;i--){dials[0]=15*i;Sample();}
  dials[17]=.16f;dials[1]=.30f;Sample();dials[3]+=.04f;dials[4]-=.06f;Sample();
  if(look!=0||Mathf.Abs(turnGoal-.16f+.04f*orbitGain*2*Mathf.PI)>.001f||Mathf.Abs(tiltGoal-11.7f*orbitGain)>.01f)throw new Exception("Pinch");
  float locked=turnGoal;
  if(Mathf.Abs(targetDistance-1.045f)>.001f)throw new Exception("Pan changed zoom");
  for(int k=0;k<2;k++){
   dials[17]=k==0?.219f:.12f;
   for(int i=0;i<14;i++)Sample();
   if((k==0&&targetDistance>.82f)||(k==1&&targetDistance<1.32f)||turnGoal!=locked)throw new Exception("Depth travel");
   yield return new WaitForSeconds(.55f);yield return new WaitForEndOfFrame();
   var snap=new Texture2D(Screen.width,Screen.height,TextureFormat.RGB24,false);
   snap.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);snap.Apply();
   File.WriteAllBytes("/tmp/azure-zoom-"+k+".png",snap.EncodeToPNG());Destroy(snap);
  }
  float stopped=targetDistance;
  dials[1]=1;dials[3]=.5f;Sample();
  if(look!=0||turnGoal!=locked||targetDistance!=stopped)throw new Exception("Hold");
  dials[1]=.2f;dials[17]=.18f;Sample();if(targetDistance!=stopped)throw new Exception("Rebase");
  Debug.Log("PASS zoom near/far, hold and rebase, both hands, roll forward/reverse, pinch and release");
  yield return TestEyes();
  Application.Quit();
 }
 void Update(){
  Sense();ReadGaze();

  if(Input.GetKeyDown(KeyCode.Space))hold=!hold;
  if(Input.GetKeyDown(KeyCode.R)){yaw=.16f;distance=1.045f;clock=0;}
  TickDeck();
  if(!deck&&Input.GetMouseButton(0))yaw+=Input.GetAxis("Mouse X")*.055f;
  if(!deck)distance=Mathf.Clamp(distance-Input.mouseScrollDelta.y*.028f,.46f,1.45f);
  if(!hold)clock=(clock+Time.unscaledDeltaTime)%5f;
  float now=Time.realtimeSinceStartup;frames++;
  if(now-then>1){status=Mathf.RoundToInt(frames/(now-then))+" FPS";if(bench)Debug.Log(status);frames=0;then=now;}
 }
 void OnPostRender(){
  if(!mat)return;
  var f=new Vector3(Mathf.Sin(yaw),0,Mathf.Cos(yaw));
  var right=new Vector3(-f.z,0,f.x);
  float angle=pitch*Mathf.Deg2Rad;
  viewUp=Vector3.up*Mathf.Cos(angle)+f*Mathf.Sin(angle);
  f=f*Mathf.Cos(angle)-Vector3.up*Mathf.Sin(angle);
  gpu.SetVector("ViewUp",viewUp);mat.SetVector("ViewUp",viewUp);atlas.SetVector("ViewUp",viewUp);
  var origin=new Vector3(.044f,1.32f,-.096f)-f*distance;
  gpu.SetVector("Origin",origin);gpu.SetVector("Right",right);gpu.SetVector("Forward",f);gpu.SetFloat("Clock",clock);
  mat.SetVector("Origin",origin);mat.SetVector("Right",right);mat.SetVector("Forward",f);mat.SetFloat("Clock",clock);mat.SetFloat("Focal",Screen.height*1.75f);
  SmokeUniforms(right);
  var scan=new Vector4(focus.x,focus.y,scanRadius,effect);mat.SetVector("Scan",scan);
  gpu.Dispatch(0,32,1,1);gpu.Dispatch(1,(n+255)/256,1,1);gpu.Dispatch(2,1,1,1);gpu.Dispatch(3,(n+255)/256,1,1);
  Align(f,right,origin);mat.SetPass(0);Graphics.DrawProceduralIndirectNow(MeshTopology.Triangles,args);
  if(effect>.001f){atlas.SetPass(0);Graphics.DrawProceduralNow(MeshTopology.Triangles,6,points.count);}
 }
 void OnDestroy(){if(atlas)Destroy(atlas);if(mat)Destroy(mat);if(webcam)webcam.Stop();socket?.Close();points?.Release();foreach(var x in new[]{v,bounds,counts,args,active,order})x?.Release();}
}
