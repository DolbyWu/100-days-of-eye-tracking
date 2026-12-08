using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEditor.XR.Management;
using UnityEditor.XR.Management.Metadata;
using UnityEditor.XR.OpenXR.Features;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.XR.Management;
using UnityEngine.XR.OpenXR;
using UnityEngine.XR.OpenXR.Features.Interactions;

namespace RotationGaze.Editor
{
    public static class BuildStation
    {
        private const string ScenePath = "Assets/Scenes/Rotation and Gaze.unity";
        private const string LoaderName = "UnityEngine.XR.OpenXR.OpenXRLoader";

        [InitializeOnLoadMethod]
        private static void UseNativePreviewOnPlay()
        {
            EditorApplication.playModeStateChanged += state =>
            {
                if (state == PlayModeStateChange.EnteredPlayMode && SceneManager.GetActiveScene().path == ScenePath)
                    EditorApplication.delayCall += NativeGamePreview;
            };
        }

        [MenuItem("Rotation/Use native-resolution Game preview")]
        private static void NativeGamePreview()
        {
            var type = typeof(EditorWindow).Assembly.GetType("UnityEditor.GameView");
            var density = type?.GetProperty("lowResolutionForAspectRatios");
            if (density == null) return;
            foreach (var window in Resources.FindObjectsOfTypeAll(type).OfType<EditorWindow>())
            {
                density.SetValue(window, false);
                window.Repaint();
            }
        }

        [MenuItem("Rotation / Gaze/Open Observation scene")]
        public static void OpenObservation()
        {
            if (AssetDatabase.LoadAssetAtPath<SceneAsset>(ScenePath) == null) Prepare();
            EditorSceneManager.OpenScene(ScenePath, OpenSceneMode.Single);
            Debug.Log("[RotationGaze] Observation scene opened.");
        }

        [MenuItem("Rotation / Gaze/Prepare project")]
        public static void Prepare()
        {
            if (!AssetDatabase.IsValidFolder("Assets/Scenes")) AssetDatabase.CreateFolder("Assets", "Scenes");
            if (!AssetDatabase.IsValidFolder("Assets/XR")) AssetDatabase.CreateFolder("Assets", "XR");
            if (AssetDatabase.LoadAssetAtPath<SceneAsset>(ScenePath) == null)
            {
                var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                var camera = new GameObject("Operator camera", typeof(Camera), typeof(AudioListener)).GetComponent<Camera>();
                camera.tag = "MainCamera";
                camera.stereoTargetEye = StereoTargetEyeMask.None;
                camera.cullingMask = 1 << 5;
                camera.orthographic = true;
                camera.allowHDR = false;
                camera.clearFlags = CameraClearFlags.SolidColor;
                camera.backgroundColor = new Color32(11, 17, 20, 255);
                var headset = new GameObject("Quest center eye", typeof(Camera), typeof(HeadsetView)).GetComponent<Camera>();
                headset.enabled = false;
                headset.cullingMask = 1 << HeadsetView.CueLayer;
                headset.clearFlags = CameraClearFlags.SolidColor;
                headset.backgroundColor = Color.black;
                headset.nearClipPlane = .025f;
                headset.farClipPlane = 20;
                headset.allowHDR = false;
                headset.stereoTargetEye = StereoTargetEyeMask.Both;
                new GameObject("Rotation and Gaze observation station", typeof(Station));
                EditorSceneManager.SaveScene(scene, ScenePath);
            }

            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
            const string path = "Assets/XR/GeneralSettings.asset";
            var general = AssetDatabase.LoadAssetAtPath<XRGeneralSettingsPerBuildTarget>(path);
            if (general == null)
            {
                general = ScriptableObject.CreateInstance<XRGeneralSettingsPerBuildTarget>();
                AssetDatabase.CreateAsset(general, path);
            }
            EditorBuildSettings.AddConfigObject(XRGeneralSettings.k_SettingsKey, general, true);
            const BuildTargetGroup group = BuildTargetGroup.Standalone;
            if (!general.HasSettingsForBuildTarget(group)) general.CreateDefaultSettingsForBuildTarget(group);
            if (!general.HasManagerSettingsForBuildTarget(group)) general.CreateDefaultManagerSettingsForBuildTarget(group);
            var settings = general.SettingsForBuildTarget(group);
            settings.InitManagerOnStart = false;
            if (!XRPackageMetadataStore.IsLoaderAssigned(LoaderName, group) &&
                !XRPackageMetadataStore.AssignLoader(settings.Manager, LoaderName, group))
                throw new BuildFailedException("Could not assign the OpenXR loader");
            FeatureHelpers.RefreshFeatures(group);
            var openXr = OpenXRSettings.GetSettingsForBuildTargetGroup(group);
            var touch = openXr.GetFeature<OculusTouchControllerProfile>();
            if (touch != null) { touch.enabled = true; EditorUtility.SetDirty(touch); }
            EditorUtility.SetDirty(settings);
            EditorUtility.SetDirty(general);

            PlayerSettings.companyName = "Rotation Gaze";
            PlayerSettings.productName = "The Invisible Reflex";
            PlayerSettings.bundleVersion = "0.2.0";
            PlayerSettings.defaultScreenWidth = 1360;
            PlayerSettings.defaultScreenHeight = 900;
            PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
            PlayerSettings.runInBackground = true;
            PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.StandaloneWindows64, false);
            PlayerSettings.SetGraphicsAPIs(BuildTarget.StandaloneWindows64, new[] { UnityEngine.Rendering.GraphicsDeviceType.Direct3D11 });
            MakeMaterial("Cue", "Unlit/Color", Color.white);
            MakeMaterial("Anatomy", "Standard", new Color32(195, 203, 190, 255));
            MakeMaterial("Pathway", "Standard", new Color32(234, 202, 116, 255));
            MakeMaterial("ReflexSkull", "RotationGaze/PorousSkull", new Color32(191, 225, 240, 255));
            MakeMaterial("ReflexBrain", "Standard", new Color32(159, 97, 119, 255));
            MakeMaterial("ReflexCerebellum", "Standard", new Color32(173, 124, 143, 255));
            MakeMaterial("ReflexBrainstem", "RotationGaze/ReflexStem", new Color32(164, 116, 149, 255));
            MakeMaterial("ReflexEye", "Standard", new Color32(225, 232, 225, 255));
            MakeMaterial("ReflexIris", "Standard", new Color32(75, 191, 190, 255));
            AssetDatabase.SaveAssets();
        }

        private static void MakeMaterial(string name, string shaderName, Color color)
        {
            if (Resources.Load<Material>(name) != null) return;
            var material = new Material(Shader.Find(shaderName));
            if (material.HasProperty("_Color")) material.color = color;
            AssetDatabase.CreateAsset(material, "Assets/Resources/" + name + ".mat");
        }

        public static void Windows()
        {
            Prepare();
            var args = Environment.GetCommandLineArgs();
            int index = Array.IndexOf(args, "-stationOutput");
            if (index < 0 || index + 1 == args.Length) throw new ArgumentException("Set -stationOutput to the standalone .exe path.");
            string output = Path.GetFullPath(args[index + 1]);
            Directory.CreateDirectory(Path.GetDirectoryName(output));
            BuildReport result = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = new[] { ScenePath }, target = BuildTarget.StandaloneWindows64, locationPathName = output
            });
            Debug.Log($"[RotationGaze] Build {result.summary.result}, {result.summary.totalSize} bytes.");
            if (result.summary.result != BuildResult.Succeeded) throw new BuildFailedException(result.summary.result.ToString());
        }
    }

    internal sealed class ImagingImport : AssetPostprocessor
    {
        private void OnPreprocessTexture()
        {
            if (!assetPath.StartsWith("Assets/Resources/Imaging/", StringComparison.Ordinal)) return;
            var texture = (TextureImporter)assetImporter;
            texture.mipmapEnabled = false;
            texture.npotScale = TextureImporterNPOTScale.None;
            texture.textureCompression = TextureImporterCompression.Uncompressed;
            texture.wrapMode = TextureWrapMode.Clamp;
            texture.filterMode = assetPath.EndsWith("-left.png") || assetPath.EndsWith("-right.png") ?
                FilterMode.Point : FilterMode.Bilinear;
        }
    }
}

