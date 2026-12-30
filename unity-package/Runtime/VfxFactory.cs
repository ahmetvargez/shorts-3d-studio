using UnityEngine;

namespace ShortsStudio.Runtime
{
    /// <summary>
    /// Builds clean procedural URP-compatible particle systems with zero Asset Store dependencies.
    /// </summary>
    public static class VfxFactory
    {
        private static Texture2D _softCircleTex;
        private static Material _particleMat;

        private static Texture2D GetSoftCircleTexture()
        {
            if (_softCircleTex != null) return _softCircleTex;
            const int size = 64;
            _softCircleTex = new Texture2D(size, size, TextureFormat.RGBA32, false);
            var center = (size - 1) * 0.5f;
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float d = Vector2.Distance(new Vector2(x, y), new Vector2(center, center)) / center;
                    float a = Mathf.Clamp01(1f - d);
                    a = a * a;
                    _softCircleTex.SetPixel(x, y, new Color(1f, 1f, 1f, a));
                }
            }
            _softCircleTex.Apply();
            return _softCircleTex;
        }

        private static Material GetParticleMaterial()
        {
            if (_particleMat != null) return _particleMat;
            Shader shader = Shader.Find("Universal Render Pipeline/Particles/Unlit")
                            ?? Shader.Find("Particles/Standard Unlit")
                            ?? Shader.Find("Sprites/Default");
            _particleMat = new Material(shader);
            _particleMat.mainTexture = GetSoftCircleTexture();
            return _particleMat;
        }

        public static GameObject CreateVfx(string vfxType, Transform parent, Vector3 localPos, float intensity = 1f)
        {
            var go = new GameObject($"VFX_{vfxType}");
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;

            if (vfxType == "warning_glow")
            {
                var light = go.AddComponent<Light>();
                light.type = LightType.Point;
                light.color = new Color(1f, 0.16f, 0.12f);
                light.range = 8f * Mathf.Max(0.5f, intensity);
                light.intensity = 4.5f * Mathf.Max(0.5f, intensity);
                return go;
            }

            var ps = go.AddComponent<ParticleSystem>();
            var main = ps.main;
            var emission = ps.emission;
            var shape = ps.shape;
            var col = ps.colorOverLifetime;
            var renderer = go.GetComponent<ParticleSystemRenderer>();
            renderer.material = GetParticleMaterial();

            main.loop = true;
            main.playOnAwake = true;
            main.simulationSpace = ParticleSystemSimulationSpace.Local;
            col.enabled = true;

            switch (vfxType)
            {
                case "toxic_gas":
                    main.startLifetime = new ParticleSystem.MinMaxCurve(1.8f, 3.0f);
                    main.startSpeed = new ParticleSystem.MinMaxCurve(0.25f, 0.65f);
                    main.startSize = new ParticleSystem.MinMaxCurve(0.55f, 1.15f);
                    main.startColor = new Color(0.32f, 0.95f, 0.22f, 0.55f);
                    main.gravityModifier = -0.06f;
                    emission.rateOverTime = 24f * intensity;
                    shape.shapeType = ParticleSystemShapeType.Box;
                    shape.scale = new Vector3(2.8f, 0.4f, 2.2f);
                    break;

                case "rain":
                    main.startLifetime = 0.85f;
                    main.startSpeed = 9.5f;
                    main.startSize = new ParticleSystem.MinMaxCurve(0.06f, 0.12f);
                    main.startColor = new Color(0.68f, 0.86f, 1.0f, 0.85f);
                    main.gravityModifier = 0.8f;
                    go.transform.localRotation = Quaternion.Euler(180f, 0f, 0f);
                    emission.rateOverTime = 140f * intensity;
                    shape.shapeType = ParticleSystemShapeType.Box;
                    shape.scale = new Vector3(4.5f, 0.2f, 4.5f);
                    renderer.renderMode = ParticleSystemRenderMode.Stretch;
                    renderer.lengthScale = 5.5f;
                    break;

                case "airflow":
                    main.startLifetime = new ParticleSystem.MinMaxCurve(0.7f, 1.2f);
                    main.startSpeed = new ParticleSystem.MinMaxCurve(2.2f, 3.5f);
                    main.startSize = new ParticleSystem.MinMaxCurve(0.14f, 0.26f);
                    main.startColor = new Color(0.20f, 0.90f, 1.0f, 0.78f);
                    main.gravityModifier = 0f;
                    go.transform.localRotation = Quaternion.Euler(-90f, 0f, 0f);
                    emission.rateOverTime = 45f * intensity;
                    shape.shapeType = ParticleSystemShapeType.Circle;
                    shape.radius = 0.45f;
                    renderer.renderMode = ParticleSystemRenderMode.Stretch;
                    renderer.lengthScale = 3.2f;
                    break;

                case "sparks":
                    main.startLifetime = new ParticleSystem.MinMaxCurve(0.25f, 0.55f);
                    main.startSpeed = new ParticleSystem.MinMaxCurve(2.5f, 5.5f);
                    main.startSize = new ParticleSystem.MinMaxCurve(0.05f, 0.11f);
                    main.startColor = new Color(1.0f, 0.85f, 0.2f, 1.0f);
                    main.gravityModifier = 1.1f;
                    emission.rateOverTime = 38f * intensity;
                    shape.shapeType = ParticleSystemShapeType.Sphere;
                    shape.radius = 0.25f;
                    break;

                default:
                    main.startColor = Color.white;
                    emission.rateOverTime = 15f * intensity;
                    break;
            }

            var grad = new Gradient();
            grad.SetKeys(
                new[] { new GradientColorKey(main.startColor.color, 0f), new GradientColorKey(main.startColor.color, 1f) },
                new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(0.8f, 0.25f), new GradientAlphaKey(0f, 1f) }
            );
            col.color = grad;
            return go;
        }
    }
}
