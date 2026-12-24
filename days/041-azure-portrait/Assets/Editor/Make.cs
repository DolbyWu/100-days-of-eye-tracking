using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
public static class Make {
 public static void Portrait(){ Build("Portrait"); }
 public static void Azure(){ Build("Azure"); }
 static void Build(string name){
  var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
  var go=new GameObject("4DV Camera",typeof(Camera),typeof(Four));
  var cam=go.GetComponent<Camera>();cam.clearFlags=CameraClearFlags.SolidColor;cam.backgroundColor=new Color(.022f,.031f,.046f);
  string path="Assets/Headshot.unity";EditorSceneManager.SaveScene(scene,path);
  EditorBuildSettings.scenes=new[]{new EditorBuildSettingsScene(path,true)};
  PlayerSettings.fullScreenMode=FullScreenMode.Windowed;PlayerSettings.defaultScreenWidth=1280;PlayerSettings.defaultScreenHeight=720;
  PlayerSettings.iOS.cameraUsageDescription="Track your index finger and thumb locally to move the 4DV effects.";
  PlayerSettings.productName=name;PlayerSettings.colorSpace=ColorSpace.Gamma;
  var report=BuildPipeline.BuildPlayer(new[]{path},"Build/"+name+".app",BuildTarget.StandaloneOSX,BuildOptions.None);
  if(report.summary.totalErrors!=0)throw new System.Exception("Build failed");
 }
}
