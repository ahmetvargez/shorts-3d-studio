using System.IO;
using ShortsStudio.Runtime;
using UnityEditor;
using UnityEngine;

namespace ShortsStudio.Editor
{
    /// <summary>
    /// Captures midpoint 1080x1920 PNG previews of every beat so Antigravity/OpenRouter can inspect framing visually.
    /// </summary>
    public static class BeatPreviewCapturer
    {
        public static string CaptureAllBeats(ShortsDirector director)
        {
            if (director == null || director.Storyboard == null)
            {
                Debug.LogError("[BeatPreviewCapturer] No loaded ShortsDirector/Storyboard.");
                return "";
            }

            var sb = director.Storyboard;
            var cam = director.cameraRig?.targetCamera ?? Camera.main;
            if (cam == null)
            {
                Debug.LogError("[BeatPreviewCapturer] No camera found.");
                return "";
            }

            string outDir = Path.Combine("renders", sb.ProjectId, "previews");
            Directory.CreateDirectory(outDir);

            var rt = new RenderTexture(sb.Width, sb.Height, 24, RenderTextureFormat.ARGB32);
            var tex = new Texture2D(sb.Width, sb.Height, TextureFormat.RGB24, false);
            var prevTarget = cam.targetTexture;
            var prevActive = RenderTexture.active;

            try
            {
                cam.targetTexture = rt;
                RenderTexture.active = rt;

                for (int i = 0; i < sb.Beats.Count; i++)
                {
                    var beat = sb.Beats[i];
                    float mid = (beat.StartS + beat.EndS) * 0.5f;
                    director.EvaluateAt(mid, triggerAudio: false);
                    cam.Render();
                    tex.ReadPixels(new Rect(0, 0, sb.Width, sb.Height), 0, 0);
                    tex.Apply();

                    string file = Path.Combine(outDir, $"beat_{i + 1:00}_{beat.Id}.png");
                    File.WriteAllBytes(file, tex.EncodeToPNG());
                    Debug.Log($"[BeatPreviewCapturer] Saved {file}");
                }
            }
            finally
            {
                cam.targetTexture = prevTarget;
                RenderTexture.active = prevActive;
                Object.DestroyImmediate(rt);
                Object.DestroyImmediate(tex);
            }

            return Path.GetFullPath(outDir);
        }
    }
}
