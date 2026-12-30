using ShortsStudio.Runtime;
using UnityEditor;
using UnityEngine;

namespace ShortsStudio.Editor
{
    /// <summary>
    /// Menu commands callable both manually and via CoplayDev/unity-mcp `execute_menu_item`.
    /// </summary>
    public static class ShortsStudioMenu
    {
        private static ShortsDirector EnsureDirector()
        {
            var director = Object.FindAnyObjectByType<ShortsDirector>();
            if (director == null)
            {
                var go = new GameObject("ShortsDirector");
                director = go.AddComponent<ShortsDirector>();
            }
            var sfxLib = LibraryImporter.ImportAllSfx();
            var sfxCtrl = director.GetComponent<SfxController>() ?? director.gameObject.AddComponent<SfxController>();
            sfxCtrl.library = sfxLib;
            director.sfxController = sfxCtrl;
            return director;
        }

        [MenuItem("ShortsStudio/1. Build Scene From Storyboard")]
        public static void BuildScene()
        {
            LibraryImporter.ImportAllMaterials();
            var director = EnsureDirector();
            director.LoadStoryboardFromFile();
            Debug.Log("[ShortsStudio] Scene built from storyboard.");
        }

        [MenuItem("ShortsStudio/2. Capture Beat Previews")]
        public static void CaptureBeatPreviews()
        {
            var director = EnsureDirector();
            if (director.Storyboard == null) director.LoadStoryboardFromFile();
            string folder = BeatPreviewCapturer.CaptureAllBeats(director);
            Debug.Log($"[ShortsStudio] Beat previews captured at {folder}");
        }

        [MenuItem("ShortsStudio/3. Record Vertical 1080x1920 MP4")]
        public static void RecordVerticalMp4()
        {
            var director = EnsureDirector();
            if (director.Storyboard == null) director.LoadStoryboardFromFile();
            VerticalRecorderRunner.StartRecording(director);
        }

        [MenuItem("ShortsStudio/4. Import SharedLibrary Materials & SFX")]
        public static void ImportSharedLibrary()
        {
            int mats = LibraryImporter.ImportAllMaterials();
            var lib = LibraryImporter.ImportAllSfx();
            Debug.Log($"[ShortsStudio] Imported {mats} materials and {lib.entries.Count} SFX clips.");
        }
    }
}
