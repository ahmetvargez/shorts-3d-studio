using System.IO;
using ShortsStudio.Runtime;
using UnityEditor;
using UnityEditor.Recorder;
using UnityEditor.Recorder.Encoder;
using UnityEditor.Recorder.Input;
using UnityEngine;

namespace ShortsStudio.Editor
{
    /// <summary>
    /// Deterministic 1080x1920 vertical video recorder using Unity Recorder with audio (SFX) capture enabled.
    /// </summary>
    [InitializeOnLoad]
    public static class VerticalRecorderRunner
    {
        private static RecorderController _controller;
        private static float _targetDurationS;
        private static bool _isRecording;

        static VerticalRecorderRunner()
        {
            EditorApplication.update += OnEditorUpdate;
            EditorApplication.playModeStateChanged += OnPlayModeChanged;
        }

        public static void StartRecording(ShortsDirector director)
        {
            if (director == null || director.Storyboard == null)
            {
                Debug.LogError("[VerticalRecorderRunner] No ShortsDirector/Storyboard found.");
                return;
            }

            var sb = director.Storyboard;
            string outDir = Path.GetFullPath(Path.Combine("renders", sb.ProjectId));
            Directory.CreateDirectory(outDir);

            var controllerSettings = ScriptableObject.CreateInstance<RecorderControllerSettings>();
            controllerSettings.SetRecordModeToTimeInterval(0f, Mathf.Max(1f, sb.TotalDurationS));
            controllerSettings.FrameRatePlayback = FrameRatePlayback.Constant;
            controllerSettings.FrameRate = sb.Fps;

            var movie = ScriptableObject.CreateInstance<MovieRecorderSettings>();
            movie.name = "VerticalShortsMovie";
            movie.Enabled = true;
            movie.OutputFormat = MovieRecorderSettings.VideoRecorderOutputFormat.MP4;
            movie.EncoderSettings = new CoreEncoderSettings
            {
                Codec = CoreEncoderSettings.OutputCodec.MP4,
                EncodingQuality = CoreEncoderSettings.VideoEncodingQuality.High,
            };
            movie.ImageInputSettings = new GameViewInputSettings
            {
                OutputWidth = sb.Width,
                OutputHeight = sb.Height,
            };
            // Capture Unity SFX AudioSources directly inside raw_video.mp4
            movie.AudioInputSettings.PreserveAudio = true;
            movie.OutputFile = Path.Combine(outDir, "raw_video");

            controllerSettings.AddRecorderSettings(movie);

            _controller = new RecorderController(controllerSettings);
            _targetDurationS = sb.TotalDurationS;
            _isRecording = true;

            EditorPrefs.SetBool("ShortsStudio_AutoRecord", true);
            EditorApplication.isPlaying = true;
        }

        private static void OnPlayModeChanged(PlayModeStateChange state)
        {
            if (state == PlayModeStateChange.EnteredPlayMode && EditorPrefs.GetBool("ShortsStudio_AutoRecord", false))
            {
                EditorPrefs.SetBool("ShortsStudio_AutoRecord", false);
                var director = Object.FindAnyObjectByType<ShortsDirector>();
                if (director != null)
                {
                    director.LoadStoryboardFromFile();
                    director.isPlaying = true;
                }
                if (_controller != null)
                {
                    _controller.PrepareRecording();
                    _controller.StartRecording();
                    Debug.Log($"[VerticalRecorderRunner] Recording started ({_targetDurationS:F2}s with audio)...");
                }
            }
            else if (state == PlayModeStateChange.EnteredEditMode && _isRecording)
            {
                _isRecording = false;
                _controller?.StopRecording();
                Debug.Log("[VerticalRecorderRunner] Recording finished.");
            }
        }

        private static void OnEditorUpdate()
        {
            if (!_isRecording || !EditorApplication.isPlaying || _controller == null) return;
            if (!_controller.IsRecording())
            {
                _isRecording = false;
                EditorApplication.isPlaying = false;
            }
        }
    }
}
