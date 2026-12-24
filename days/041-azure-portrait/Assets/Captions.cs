using System;
using System.IO;
using System.Threading.Tasks;
using UnityEngine;
public partial class Four {
 int previous=-1,lastFocus=-1,captionIndex=-1;
 float lastLook=-10;
 Task<string> pending;
 string[] links={
 "The optic nerve carries visual signals from the retina. The visual cortex at the back of the brain helps process them.",
 "Signals from the cochlea travel through the brainstem and thalamus to the auditory cortex in the temporal lobe.",
 "When someone speaks, visible lip movements can help you interpret speech sounds, especially in background noise."
 };
 string[] generated=new string[3];
 string LinkName=>previous<0?"":names[previous]+" + "+names[current];
 void Captions(){
  if(Input.GetKeyDown(KeyCode.R)||Input.GetKeyDown(KeyCode.Escape)){
    previous=lastFocus=captionIndex=-1;lastLook=-10;
  }
  if(Active>=0){
    if(Active!=lastFocus){
     previous=Time.unscaledTime-lastLook<6?lastFocus:-1;
     lastFocus=Active;
    }
    lastLook=Time.unscaledTime;
    captionIndex=previous<0?-1:previous+current-1;
  }
  if(pending!=null&&pending.IsCompleted)pending=null;
  if(eye.Pinned<0||captionIndex<0||pending!=null||generated[captionIndex]!=null)return;
  int slot=captionIndex;
  generated[slot]="";
  string tool=Path.GetFullPath(Path.Combine(Application.dataPath,Application.isEditor?"../Tools/Explain":"../../../Tools/Explain"));
  if(!File.Exists(tool))return;
  pending=Task.Run(()=>{
    try{
     var info=new System.Diagnostics.ProcessStartInfo(tool,"\""+links[slot]+"\""){UseShellExecute=false,RedirectStandardOutput=true};
     using(var proc=System.Diagnostics.Process.Start(info)){
      if(!proc.WaitForExit(18000)){proc.Kill();return "";}
      var result=proc.StandardOutput.ReadToEnd().Trim();
      if(proc.ExitCode==0&&result!="OFFLINE"&&result.Length>10&&result.Length<155)generated[slot]=result;
     }
    }catch(Exception){}
    return "";
  });
 }
}
