using UnityEngine;

namespace ShortsStudio.Runtime
{
    /// <summary>
    /// Animated translucent rising/draining water volume for flood & sump-drain explainer beats.
    /// </summary>
    public class WaterVolume : MonoBehaviour
    {
        public Vector2 footprint = new Vector2(3.6f, 3.0f);
        public float maxHeight = 1.8f;
        private Transform _meshTransform;
        private Material _waterMat;
        private float _level;

        public void Initialize()
        {
            if (_meshTransform != null) return;
            var cube = GameObject.CreatePrimitive(PrimitiveType.Cube);
            cube.name = "WaterMesh";
            var col = cube.GetComponent<Collider>();
            if (col != null) DestroyImmediate(col);
            cube.transform.SetParent(transform, false);
            _meshTransform = cube.transform;

            Shader shader = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
            _waterMat = new Material(shader);
            _waterMat.color = new Color(0.12f, 0.56f, 0.88f, 0.62f);
            if (_waterMat.HasProperty("_Surface"))
            {
                _waterMat.SetFloat("_Surface", 1f);
                _waterMat.SetFloat("_Blend", 0f);
                _waterMat.SetOverrideTag("RenderType", "Transparent");
                _waterMat.renderQueue = 3000;
            }
            if (_waterMat.HasProperty("_Smoothness")) _waterMat.SetFloat("_Smoothness", 0.92f);
            cube.GetComponent<Renderer>().sharedMaterial = _waterMat;
            SetLevel(0f);
        }

        public void SetLevel(float normalizedLevel)
        {
            Initialize();
            _level = Mathf.Clamp01(normalizedLevel);
            float h = Mathf.Max(0.001f, maxHeight * _level);
            _meshTransform.gameObject.SetActive(_level > 0.005f);
            _meshTransform.localScale = new Vector3(footprint.x, h, footprint.y);
            _meshTransform.localPosition = new Vector3(0f, h * 0.5f, 0f);
        }

        public void AnimateRipple(float timeS)
        {
            if (_meshTransform != null && _level > 0.005f)
            {
                float bob = Mathf.Sin(timeS * 3.8f) * 0.015f;
                float h = Mathf.Max(0.01f, maxHeight * _level + bob);
                _meshTransform.localScale = new Vector3(footprint.x, h, footprint.y);
                _meshTransform.localPosition = new Vector3(0f, h * 0.5f, 0f);
            }
        }
    }
}
