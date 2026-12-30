using System.Collections.Generic;
using UnityEngine;

namespace ShortsStudio.Runtime
{
    /// <summary>
    /// 9:16 vertical framing camera rig with presets, smooth easing, orbit mode, and impact shake.
    /// </summary>
    public class DirectorCameraRig : MonoBehaviour
    {
        public Camera targetCamera;

        private static readonly Dictionary<string, (Vector3 pos, Vector3 look, float fov)> Presets =
            new Dictionary<string, (Vector3, Vector3, float)>
            {
                { "isometric_overview", (new Vector3(0.0f, 3.8f, -10.8f), new Vector3(0f, 1.4f, 0f), 42f) },
                { "interior_closeup", (new Vector3(0.0f, 1.9f, -6.2f), new Vector3(0f, 1.25f, 0f), 46f) },
                { "vent_closeup", (new Vector3(2.4f, 4.1f, -6.8f), new Vector3(0.4f, 3.0f, 0f), 42f) },
                { "storm_wide", (new Vector3(-1.4f, 4.6f, -11.5f), new Vector3(0f, 2.0f, 0f), 46f) },
                { "drain_low", (new Vector3(1.8f, 1.4f, -6.6f), new Vector3(0f, 0.55f, 0f), 44f) },
                { "hero_orbit", (new Vector3(0.0f, 3.9f, -10.5f), new Vector3(0f, 1.5f, 0f), 42f) },
            };

        public static (Vector3 pos, Vector3 look, float fov) ResolveCameraPose(CameraSpec spec)
        {
            if (spec == null) return Presets["isometric_overview"];
            if (spec.Mode == "custom" && spec.Position != null && spec.Position.Length >= 3)
            {
                Vector3 pos = Storyboard.ToVector3(spec.Position, Presets["isometric_overview"].pos);
                Vector3 look = Storyboard.ToVector3(spec.LookAt, new Vector3(0f, 1.4f, 0f));
                return (pos, look, spec.Fov > 5f ? spec.Fov : 44f);
            }
            if (!string.IsNullOrWhiteSpace(spec.Preset) && Presets.TryGetValue(spec.Preset, out var preset))
            {
                return (preset.pos, preset.look, spec.Fov > 5f ? spec.Fov : preset.fov);
            }
            return Presets["isometric_overview"];
        }

        public void Evaluate(CameraSpec prev, CameraSpec cur, float beatElapsed, float beatDuration)
        {
            if (targetCamera == null) return;
            var to = ResolveCameraPose(cur);
            var from = prev != null ? ResolveCameraPose(prev) : to;

            float blend = 1f;
            if (cur != null && cur.Transition == "smooth" && cur.TransitionS > 0.01f)
            {
                blend = PopInAnimator.EaseInOutCubic(beatElapsed / cur.TransitionS);
            }
            else if (cur != null && cur.Transition == "cut")
            {
                blend = 1f;
            }

            Vector3 pos = Vector3.Lerp(from.pos, to.pos, blend);
            Vector3 look = Vector3.Lerp(from.look, to.look, blend);
            float fov = Mathf.Lerp(from.fov, to.fov, blend);

            if (cur != null && cur.Transition == "orbit" && Mathf.Abs(cur.OrbitSpeedDeg) > 0.01f)
            {
                float angle = cur.OrbitSpeedDeg * beatElapsed;
                Vector3 offset = Quaternion.Euler(0f, angle, 0f) * (pos - look);
                pos = look + offset;
            }

            if (cur != null && cur.ShakeIntensity > 0.001f && beatElapsed <= Mathf.Max(0.1f, cur.ShakeDurationS))
            {
                float decay = 1f - Mathf.Clamp01(beatElapsed / Mathf.Max(0.1f, cur.ShakeDurationS));
                float sx = Mathf.Sin(beatElapsed * 57f) * cur.ShakeIntensity * decay;
                float sy = Mathf.Cos(beatElapsed * 63f) * cur.ShakeIntensity * decay * 0.7f;
                pos += new Vector3(sx, sy, 0f);
            }

            targetCamera.transform.position = pos;
            targetCamera.transform.LookAt(look);
            targetCamera.fieldOfView = fov;
        }
    }
}
