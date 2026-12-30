using System;
using System.IO;
using ShortsStudio.Runtime;
using UnityEditor;
using UnityEngine;

namespace ShortsStudio.Editor
{
    /// <summary>
    /// CLI entry point for headless/batch invocation:
    /// Unity -projectPath <proj> -executeMethod ShortsStudio.Editor.BatchRunner.RenderFromCli -storyboard <path>
    /// </summary>
    public static class BatchRunner
    {
        public static void RenderFromCli()
        {
            string sbPath = GetArg("-storyboard") ?? "Assets/StreamingAssets/current_storyboard.json";
            if (!File.Exists(sbPath))
            {
                Debug.LogError($"[BatchRunner] Storyboard missing: {sbPath}");
                EditorApplication.Exit(1);
                return;
            }

            LibraryImporter.ImportAllMaterials();
            var sfxLib = LibraryImporter.ImportAllSfx();

            var go = new GameObject("ShortsDirector");
            var director = go.AddComponent<ShortsDirector>();
            director.storyboardPath = sbPath;
            var sfxCtrl = go.AddComponent<SfxController>();
            sfxCtrl.library = sfxLib;
            director.sfxController = sfxCtrl;

            director.LoadStoryboardFromFile(sbPath);
            BeatPreviewCapturer.CaptureAllBeats(director);
            VerticalRecorderRunner.StartRecording(director);
        }

        private static string GetArg(string name)
        {
            string[] args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (string.Equals(args[i], name, StringComparison.OrdinalIgnoreCase))
                {
                    return args[i + 1];
                }
            }
            return null;
        }
    }
}
