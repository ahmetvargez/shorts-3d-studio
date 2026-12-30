using UnityEngine;

namespace ShortsStudio.Runtime
{
    /// <summary>
    /// Deterministic easing and pop-in/spin animation helpers evaluated from timeline time.
    /// </summary>
    public static class PopInAnimator
    {
        public static float EaseOutBack(float t)
        {
            t = Mathf.Clamp01(t);
            const float c1 = 1.70158f;
            const float c3 = c1 + 1f;
            return 1f + c3 * Mathf.Pow(t - 1f, 3f) + c1 * Mathf.Pow(t - 1f, 2f);
        }

        public static float EaseInOutCubic(float t)
        {
            t = Mathf.Clamp01(t);
            return t < 0.5f ? 4f * t * t * t : 1f - Mathf.Pow(-2f * t + 2f, 3f) / 2f;
        }

        public static Vector3 EvaluatePopScale(Vector3 targetScale, float elapsed, float duration)
        {
            if (duration <= 0.001f) return elapsed >= 0f ? targetScale : Vector3.zero;
            if (elapsed <= 0f) return Vector3.zero;
            if (elapsed >= duration) return targetScale;
            float k = EaseOutBack(elapsed / duration);
            return targetScale * Mathf.Max(0f, k);
        }
    }
}
