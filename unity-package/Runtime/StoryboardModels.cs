using System;
using System.Collections.Generic;
using Newtonsoft.Json;
using UnityEngine;

namespace ShortsStudio.Runtime
{
    [Serializable]
    public class WordTiming
    {
        [JsonProperty("text")] public string Text = "";
        [JsonProperty("start_s")] public float StartS;
        [JsonProperty("end_s")] public float EndS;
    }

    [Serializable]
    public class CameraSpec
    {
        [JsonProperty("mode")] public string Mode = "preset";
        [JsonProperty("preset")] public string Preset = "isometric_overview";
        [JsonProperty("position")] public float[] Position;
        [JsonProperty("look_at")] public float[] LookAt;
        [JsonProperty("fov")] public float Fov = 45f;
        [JsonProperty("transition")] public string Transition = "smooth";
        [JsonProperty("transition_s")] public float TransitionS = 0.6f;
        [JsonProperty("orbit_speed_deg")] public float OrbitSpeedDeg;
        [JsonProperty("shake_intensity")] public float ShakeIntensity;
        [JsonProperty("shake_duration_s")] public float ShakeDurationS;
    }

    [Serializable]
    public class BeatAction
    {
        [JsonProperty("type")] public string Type = "";
        [JsonProperty("target")] public string Target = "";
        [JsonProperty("asset_id")] public string AssetId;
        [JsonProperty("primitive_shape")] public string PrimitiveShape;
        [JsonProperty("position")] public float[] Position;
        [JsonProperty("rotation")] public float[] Rotation;
        [JsonProperty("scale")] public float[] Scale;
        [JsonProperty("material_id")] public string MaterialId;
        [JsonProperty("color_hex")] public string ColorHex;
        [JsonProperty("vfx_type")] public string VfxType;
        [JsonProperty("enabled")] public bool Enabled = true;
        [JsonProperty("intensity")] public float Intensity = 1f;
        [JsonProperty("water_level")] public float? WaterLevel;
        [JsonProperty("cutaway_plane")] public float[] CutawayPlane;
        [JsonProperty("spin_axis")] public float[] SpinAxis;
        [JsonProperty("spin_dps")] public float SpinDps;
        [JsonProperty("sfx_id")] public string SfxId;
        [JsonProperty("sfx_loop")] public bool SfxLoop;
        [JsonProperty("sfx_volume")] public float SfxVolume = 0.7f;
        [JsonProperty("delay_s")] public float DelayS;
        [JsonProperty("duration_s")] public float DurationS = 0.45f;
    }

    [Serializable]
    public class Beat
    {
        [JsonProperty("id")] public string Id = "";
        [JsonProperty("title")] public string Title = "";
        [JsonProperty("narration")] public string Narration = "";
        [JsonProperty("pause_after_s")] public float PauseAfterS = 0.22f;
        [JsonProperty("start_s")] public float StartS;
        [JsonProperty("end_s")] public float EndS;
        [JsonProperty("words")] public List<WordTiming> Words = new List<WordTiming>();
        [JsonProperty("camera")] public CameraSpec Camera = new CameraSpec();
        [JsonProperty("actions")] public List<BeatAction> Actions = new List<BeatAction>();
        [JsonProperty("sfx_cue")] public string SfxCue;
        [JsonProperty("sfx_loop")] public string SfxLoop;
        [JsonProperty("sfx_volume")] public float SfxVolume = 0.7f;
    }

    [Serializable]
    public class EnvironmentSpec
    {
        [JsonProperty("hdri_id")] public string HdriId;
        [JsonProperty("lighting_mood")] public string LightingMood = "daylight";
        [JsonProperty("ground_material_id")] public string GroundMaterialId;
        [JsonProperty("ambient_color_hex")] public string AmbientColorHex = "#D7E3F0";
        [JsonProperty("sky_color_hex")] public string SkyColorHex = "#6B92B8";
    }

    [Serializable]
    public class VoiceSpec
    {
        [JsonProperty("provider")] public string Provider = "edge";
        [JsonProperty("voice")] public string Voice = "en-US-ChristopherNeural";
        [JsonProperty("rate")] public string Rate = "+5%";
        [JsonProperty("pitch")] public string Pitch = "+0Hz";
        [JsonProperty("subtitle_style")] public string SubtitleStyle = "viral_yellow";
    }

    [Serializable]
    public class Storyboard
    {
        [JsonProperty("schema_version")] public string SchemaVersion = "1.0";
        [JsonProperty("project_id")] public string ProjectId = "demo";
        [JsonProperty("title")] public string Title = "";
        [JsonProperty("fps")] public int Fps = 30;
        [JsonProperty("width")] public int Width = 1080;
        [JsonProperty("height")] public int Height = 1920;
        [JsonProperty("voice")] public VoiceSpec Voice = new VoiceSpec();
        [JsonProperty("environment")] public EnvironmentSpec Environment = new EnvironmentSpec();
        [JsonProperty("assets_required")] public List<string> AssetsRequired = new List<string>();
        [JsonProperty("sfx_required")] public List<string> SfxRequired = new List<string>();
        [JsonProperty("beats")] public List<Beat> Beats = new List<Beat>();
        [JsonProperty("total_duration_s")] public float TotalDurationS;

        public static Vector3 ToVector3(float[] arr, Vector3 fallback)
        {
            if (arr == null || arr.Length < 3) return fallback;
            return new Vector3(arr[0], arr[1], arr[2]);
        }

        public static Color ToColor(string hex, Color fallback)
        {
            if (string.IsNullOrWhiteSpace(hex)) return fallback;
            return ColorUtility.TryParseHtmlString(hex, out var color) ? color : fallback;
        }
    }
}
