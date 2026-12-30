using UnityEngine;

namespace ShortsStudio.Runtime
{
    /// <summary>
    /// Updates global cutaway plane parameters consumed by ShortsStudio/CutawayLit shader.
    /// </summary>
    public class CutawayController : MonoBehaviour
    {
        private static readonly int CutPlaneId = Shader.PropertyToID("_CutPlane");
        private static readonly int CutEnabledId = Shader.PropertyToID("_CutEnabled");

        public void SetCutaway(bool enabled, Vector4 plane)
        {
            Shader.SetGlobalFloat(CutEnabledId, enabled ? 1f : 0f);
            Shader.SetGlobalVector(CutPlaneId, plane);
        }

        private void OnDisable()
        {
            Shader.SetGlobalFloat(CutEnabledId, 0f);
        }
    }
}
