using UnityEngine;
public partial class Four {
 Material bone; ComputeBuffer cloud;
 readonly Vector4[] samples=new Vector4[24000];
 readonly Vector4[] seeds=new Vector4[8192];
 int used,segment;
 ComputeBuffer seedBuffer;
 Vector3 scanEye,scanFwd,scanSide;
 Vector4 scan;
 float scanRadius=.157f;
 void InitScan(){
  bone=new Material(Resources.Load<Shader>("Bone"));
  cloud=new ComputeBuffer(samples.Length,16);
  var rng=new System.Random(39);
  for(int i=0;i<seeds.Length;i++){
   float a=(float)rng.NextDouble()*6.283185f,z=(float)rng.NextDouble()*2-1,r=Mathf.Sqrt(1-z*z);
   seeds[i]=new Vector3(r*Mathf.Cos(a),z,r*Mathf.Sin(a))*(.82f+.18f*(float)rng.NextDouble());
  }
  seedBuffer=new ComputeBuffer(seeds.Length,16);seedBuffer.SetData(seeds);
  bone.SetBuffer("Seeds",seedBuffer);bone.SetBuffer("Cloud",cloud);
 }
 Vector3 W(Vector3 p)=>new Vector3(.044f,1.32f,-.096f)+.51f*new Vector3(-.752f*p.x+.659f*p.z,p.y-.258f,.659f*p.x+.752f*p.z);
 void Oval(Vector3 a,Vector3 b,float r,float width=1){
  Vector3 d=W(b)-W(a);
  int id=segment++;
  var center=W(a)+d*.5f;
  var v=center-scanEye;
  float z=Vector3.Dot(v,scanFwd);
  var xy=new Vector2(Vector3.Dot(v,scanSide),Vector3.Dot(v,viewUp))*1.75f;
  var delta=xy-new Vector2(scan.x,scan.y)*z;
  float bound=scan.z*z+(d.magnitude+r*width)*1.65f+.013f;
  if(z<=0||delta.sqrMagnitude>bound*bound)return;
  var rot=Quaternion.FromToRotation(Vector3.up,d.normalized);
  var size=new Vector3(r*width,d.magnitude+r*.65f,r)*.5f;
  int count=Mathf.Clamp(Mathf.RoundToInt(1800000*r*(r+d.magnitude)*width),24,5600);
  var ax=rot*Vector3.right*size.x;var ay=rot*Vector3.up*size.y;var az=rot*Vector3.forward*size.z;
  for(int i=0;i<count;i+=32){
   samples[used++]=new Vector4(center.x,center.y,center.z,(id*557+i)&8191);
   samples[used++]=new Vector4(ax.x,ax.y,ax.z,count-i);
   samples[used++]=ay;samples[used++]=az;
  }
 }
 void Dot(Vector3 p,float r)=>Oval(p,p+Vector3.up*.0002f,r);
 void Rod(Vector3 a,Vector3 b,float r){
  Oval(a,b,r); Dot(a,r*1.4f);Dot(b,r*1.4f);
 }
 Vector3 V(float x,float y,float z=0)=>new Vector3(x,y,z);
 void Skeleton(Vector3 o,Vector3 f,Vector3 right){
  if(scan.w<.001f)return;
  if(!bone)InitScan();
  bone.SetVector("Origin",o);bone.SetVector("Fwd",f);bone.SetVector("Side",right);bone.SetVector("Up",viewUp);
  bone.SetVector("Scan",scan);
  used=segment=0;scanEye=o;scanSide=right;scanFwd=f;
  float t=clock;
  float S(float a,float b)=>Mathf.SmoothStep(0,1,Mathf.InverseLerp(a,b,t));
  float rise=S(2.46f,2.98f),turn=S(2.40f,3.02f);
  Vector3 head=V(-.31f-.056f*S(0,1)+.035f*S(1.8f,2.35f)+.127f*rise+.008f*S(3,4),.156f+.026f*S(0,1)-.012f*S(1,2)+.289f*rise+.021f*S(3,4),-.058f-.034f*S(0,1)+.251f*turn);
  Vector3 face=V(-.52f+.26f*rise,-.85f+.72f*rise,.08f+.85f*turn).normalized;
  Vector3 side=Vector3.Cross(Vector3.up,face).normalized,up=Vector3.Cross(face,side);
  Vector3 H(float a,float b,float c=0)=>head+a*face+b*up+c*side;
  Oval(H(-.039f,.012f),H(.016f,.012f),.056f);
  Oval(H(.012f,0),H(.08f,-.014f),.029f);
  Vector3 shoulder=V(-.085f,.418f+.025f*rise,-.075f),hip=V(.222f,.313f,-.027f);
  Vector3 spine(float a)=>Vector3.Lerp(shoulder,hip,a)+V(0,.062f*Mathf.Sin(a*3.14f));
  void Chain(Vector3 a,Vector3 b,int n,float r,Vector3 arch){
   for(int i=0;i<n;i++){
    float u=(i+.5f)/n;
    Vector3 p=Vector3.Lerp(a,b,u)+arch*Mathf.Sin(u*Mathf.PI);
    float v=(i+1f)/n;float w=i/(float)n;Oval(Vector3.Lerp(a,b,w)+arch*Mathf.Sin(w*Mathf.PI),Vector3.Lerp(a,b,v)+arch*Mathf.Sin(v*Mathf.PI),r*.68f);Dot(p,r);Oval(p,p+Vector3.up*r*1.55f,r*.35f);
   }
  }
  Chain(head-face*.035f,shoulder,10,.018f,V(0,.019f));
  Chain(shoulder,hip,17,.017f,V(0,.062f));
  Vector3 tail=hip;
  for(int i=1;i<=23;i++){
   float u=i/23f;
   Vector3 p=V(.222f+.232f*u,.047f+.266f*Mathf.Pow(1-u,4),-.027f+.35f*u*u);
   Oval(tail,p,.014f-.007f*u);tail=p;
  }
  for(int s=-1;s<=1;s+=2){
   Rod(H(-.02f,-.02f,s*.038f),H(.068f,-.041f,s*.016f),.009f);
   Rod(H(.068f,-.041f,s*.016f),H(.071f,-.041f),.007f);
   Vector3 Eye(float a)=>H(.04f+.023f*Mathf.Cos(a),.009f+.024f*Mathf.Sin(a),s*(.041f-.008f*Mathf.Cos(a)));
   for(int i=0;i<14;i++)Oval(Eye(i*.449f),Eye((i+1)*.449f),.006f);
   Rod(H(.033f,-.015f,s*.044f),H(-.024f,-.014f,s*.047f),.008f);
   for(int i=0;i<12;i++){
    float u=i/11f;Vector3 root=spine(.025f+.55f*u);
    float size=.65f+.35f*Mathf.Sin(u*2.9f);
    Vector3 Rib(float a)=>root+V(.04f*Mathf.Sin(a),-.112f*size*(1-Mathf.Cos(a)),s*.099f*size*Mathf.Sin(a));
    for(int j=0;j<11;j++)Oval(Rib(j*.249f),Rib((j+1)*.249f),.0047f);
   }
   Vector3 sh=shoulder+V(-.042f,-.108f,.08f*s),el=V(-.052f,.202f,-.082f+s*.074f),w=V(-.153f,.053f,-.08f+s*.074f);
   Oval(sh,shoulder+V(.046f,.003f,s*.064f),.024f,1.55f);
   Rod(sh,el,.012f);Rod(el,w,.01f);Rod(el+V(.014f,0),w+V(.01f,0),.006f);
   Vector3 h=hip+V(0,0,s*.083f),k=h+V(-.142f,-.122f),ank=h+V(.023f,-.189f),paw=h+V(-.068f,-.266f);
   Oval(hip,h,.034f);Rod(h,k,.017f);Rod(k,ank,.013f);Rod(ank,paw,.011f);
   foreach(var foot in new[]{w,paw})for(int j=-1;j<=1;j++)Rod(foot,foot+V(-.052f,-.021f,j*.015f),.006f);
  }

  if(used>0)cloud.SetData(samples,0,0,used);
  bone.SetPass(0);
  if(used>0)Graphics.DrawProceduralNow(MeshTopology.Triangles,6,used*8);
 }
}
