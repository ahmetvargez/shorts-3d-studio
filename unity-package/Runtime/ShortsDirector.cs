using System;
using System.Collections.Generic;
using System.IO;
using Newtonsoft.Json;
using UnityEngine;

namespace ShortsStudio.Runtime
{
    /// <summary>
    /// Deterministic, audio-first vertical video director.
    /// Evaluates scene actors, VFX, cutaway planes, water volume, camera rig, and SFX at any time t.
    /// </summary>
    public class ShortsDirector : MonoBehaviour
    {
        [Header("Storyboard Source")]
        public string storyboardPath = "Assets/StreamingAssets/current_storyboard.json";
        public bool autoPlayOnStart = true;

        [Header("Dependencies")]
        public DirectorCameraRig cameraRig;
        public CutawayController cutawayController;
        public SfxController sfxController;
        public WaterVolume waterVolume;
        public Transform actorRoot;

        [Header("Runtime Playback")]
        public float currentTimeS;
        public bool isPlaying;
        public Storyboard Storyboard { get; private set; }

        private readonly Dictionary<string, GameObject> _actors = new Dictionary<string, GameObject>();
        private readonly Dictionary<string, Vector3> _baseScales = new Dictionary<string, Vector3>();
        private readonly Dictionary<string, GameObject> _vfxObjects = new Dictionary<string, GameObject>();
        private readonly Dictionary<string, Vector3> _spinAxes = new Dictionary<string, Vector3>();
        private readonly Dictionary<string, float> _spinDps = new Dictionary<string, float>();
        private readonly HashSet<string> _triggeredOneShots = new HashSet<string>();
        private int _lastBeatIndex = -1;
        private string _activeBeatLoop;

        public void LoadStoryboardFromFile(string absoluteOrProjectPath = null)
        {
            string path = string.IsNullOrWhiteSpace(absoluteOrProjectPath) ? storyboardPath : absoluteOrProjectPath;
            if (!File.Exists(path))
            {
                Debug.LogError($"[ShortsDirector] Storyboard file not found: {path}");
                return;
            }
            string json = File.ReadAllText(path);
            Storyboard = JsonConvert.DeserializeObject<Storyboard>(json);
            BuildBaseEnvironment();
            ResetPlayback();
            EvaluateAt(0f, triggerAudio: false);
            Debug.Log($"[ShortsDirector] Loaded '{Storyboard.Title}' ({Storyboard.Beats.Count} beats, {Storyboard.TotalDurationS:F2}s)");
        }

        private void Start()
        {
            if (Storyboard == null && File.Exists(storyboardPath))
            {
                LoadStoryboardFromFile(storyboardPath);
            }
            if (autoPlayOnStart && Storyboard != null)
            {
                isPlaying = true;
            }
        }

        private void Update()
        {
            if (sfxController != null) sfxController.TickFades(Time.deltaTime);
            if (!isPlaying || Storyboard == null) return;

            currentTimeS += Time.deltaTime;
            EvaluateAt(currentTimeS, triggerAudio: Application.isPlaying);

            if (currentTimeS >= Storyboard.TotalDurationS)
            {
                isPlaying = false;
                if (sfxController != null) sfxController.StopAllLoops();
            }
        }

        public void ResetPlayback()
        {
            currentTimeS = 0f;
            _lastBeatIndex = -1;
            _activeBeatLoop = null;
            _triggeredOneShots.Clear();
            _spinAxes.Clear();
            _spinDps.Clear();
            if (sfxController != null) sfxController.StopAllLoops();
        }

        public void BuildBaseEnvironment()
        {
            if (actorRoot == null)
            {
                var rootGo = GameObject.Find("ShortsActors") ?? new GameObject("ShortsActors");
                actorRoot = rootGo.transform;
            }

            // Clear old spawned actors & VFX
            for (int i = actorRoot.childCount - 1; i >= 0; i--)
            {
                DestroyImmediate(actorRoot.GetChild(i).gameObject);
            }
            _actors.Clear();
            _baseScales.Clear();
            _vfxObjects.Clear();

            if (cameraRig == null)
            {
                cameraRig = GetComponent<DirectorCameraRig>() ?? gameObject.AddComponent<DirectorCameraRig>();
            }
            if (cameraRig.targetCamera == null)
            {
                cameraRig.targetCamera = Camera.main ?? FindAnyObjectByType<Camera>();
            }

            if (cutawayController == null)
            {
                cutawayController = GetComponent<CutawayController>() ?? gameObject.AddComponent<CutawayController>();
            }

            if (sfxController == null)
            {
                sfxController = GetComponent<SfxController>() ?? gameObject.AddComponent<SfxController>();
            }

            if (waterVolume == null)
            {
                var wGo = GameObject.Find("WaterVolume") ?? new GameObject("WaterVolume");
                wGo.transform.position = new Vector3(0f, 0.02f, 0f);
                waterVolume = wGo.GetComponent<WaterVolume>() ?? wGo.AddComponent<WaterVolume>();
            }
            waterVolume.Initialize();

            // Apply environment sky & ambient color
            if (Storyboard?.Environment != null)
            {
                if (cameraRig.targetCamera != null)
                {
                    cameraRig.targetCamera.clearFlags = CameraClearFlags.SolidColor;
                    cameraRig.targetCamera.backgroundColor = Storyboard.ToColor(
                        Storyboard.Environment.SkyColorHex,
                        new Color(0.42f, 0.57f, 0.72f)
                    );
                }
                RenderSettings.ambientLight = Storyboard.ToColor(
                    Storyboard.Environment.AmbientColorHex,
                    new Color(0.84f, 0.89f, 0.94f)
                );
            }

            // Ensure ground plane
            var ground = GameObject.Find("GroundPlane");
            if (ground == null)
            {
                ground = GameObject.CreatePrimitive(PrimitiveType.Plane);
                ground.name = "GroundPlane";
                ground.transform.position = Vector3.zero;
                ground.transform.localScale = new Vector3(3f, 1f, 3f);
                var rend = ground.GetComponent<Renderer>();
                var mat = LoadMaterialFromLibrary(Storyboard?.Environment?.GroundMaterialId)
                          ?? CreateFallbackMaterial(new Color(0.32f, 0.28f, 0.23f), 0.15f);
                rend.sharedMaterial = mat;
            }

            // Ensure directional sunlight
            if (FindAnyObjectByType<Light>() == null)
            {
                var sunGo = new GameObject("SunLight");
                var sun = sunGo.AddComponent<Light>();
                sun.type = LightType.Directional;
                sun.intensity = 1.6f;
                sun.shadows = LightShadows.Soft;
                sunGo.transform.rotation = Quaternion.Euler(48f, -35f, 0f);
            }
        }

        public void EvaluateAt(float timeS, bool triggerAudio)
        {
            if (Storyboard == null || Storyboard.Beats.Count == 0) return;
            currentTimeS = Mathf.Clamp(timeS, 0f, Mathf.Max(0.01f, Storyboard.TotalDurationS));

            // Identify active beat
            int curIdx = Storyboard.Beats.Count - 1;
            for (int i = 0; i < Storyboard.Beats.Count; i++)
            {
                float nextStart = (i + 1 < Storyboard.Beats.Count) ? Storyboard.Beats[i + 1].StartS : Storyboard.TotalDurationS + 1f;
                if (currentTimeS >= Storyboard.Beats[i].StartS && currentTimeS < nextStart)
                {
                    curIdx = i;
                    break;
                }
            }

            // Trigger beat-level SFX on beat transitions
            if (triggerAudio && curIdx != _lastBeatIndex && sfxController != null)
            {
                var entering = Storyboard.Beats[curIdx];
                if (!string.IsNullOrWhiteSpace(entering.SfxCue))
                {
                    sfxController.PlayOneShot(entering.SfxCue, entering.SfxVolume);
                }
                if (!string.Equals(entering.SfxLoop, _activeBeatLoop, StringComparison.OrdinalIgnoreCase))
                {
                    if (!string.IsNullOrWhiteSpace(_activeBeatLoop))
                    {
                        sfxController.StopLoop("beat_ambient", 0.3f);
                    }
                    _activeBeatLoop = entering.SfxLoop;
                    if (!string.IsNullOrWhiteSpace(_activeBeatLoop))
                    {
                        sfxController.PlayLoop("beat_ambient", _activeBeatLoop, entering.SfxVolume * 0.7f, 0.3f);
                    }
                }
                _lastBeatIndex = curIdx;
            }

            // Reset dynamic spin registry each deterministic evaluation pass
            _spinAxes.Clear();
            _spinDps.Clear();
            float targetWater = 0f;

            // Apply all actions from beat 0 up to curIdx deterministically
            for (int bi = 0; bi <= curIdx; bi++)
            {
                var beat = Storyboard.Beats[bi];
                for (int ai = 0; ai < beat.Actions.Count; ai++)
                {
                    var action = beat.Actions[ai];
                    float actStart = beat.StartS + action.DelayS;
                    if (currentTimeS < actStart) continue;

                    float elapsed = currentTimeS - actStart;
                    string actionKey = $"{bi}_{ai}_{action.Type}_{action.Target}";

                    if (triggerAudio && !_triggeredOneShots.Contains(actionKey))
                    {
                        _triggeredOneShots.Add(actionKey);
                        HandleActionAudio(action, actionKey);
                    }

                    ApplyAction(action, elapsed, ref targetWater);
                }
            }

            // Update water volume & subtle ripple
            if (waterVolume != null)
            {
                waterVolume.SetLevel(targetWater);
                waterVolume.AnimateRipple(currentTimeS);
            }

            // Evaluate continuous spins deterministically
            foreach (var kv in _spinDps)
            {
                if (_actors.TryGetValue(kv.Key, out var actor) && _spinAxes.TryGetValue(kv.Key, out var axis))
                {
                    actor.transform.localRotation = Quaternion.AngleAxis(kv.Value * currentTimeS, axis.normalized);
                }
            }

            // Evaluate camera rig
            var prevBeat = curIdx > 0 ? Storyboard.Beats[curIdx - 1] : null;
            var curBeat = Storyboard.Beats[curIdx];
            float beatElapsed = Mathf.Max(0f, currentTimeS - curBeat.StartS);
            float beatDur = Mathf.Max(0.1f, curBeat.EndS - curBeat.StartS);
            cameraRig?.Evaluate(prevBeat?.Camera, curBeat.Camera, beatElapsed, beatDur);
        }

        private void HandleActionAudio(BeatAction action, string key)
        {
            if (sfxController == null) return;
            if (action.Type == "stop_sfx" && !string.IsNullOrWhiteSpace(action.SfxId))
            {
                sfxController.StopLoop(action.SfxId, 0.25f);
                return;
            }
            string sfxId = SfxController.DefaultSfxForAction(action);
            if (string.IsNullOrWhiteSpace(sfxId)) return;

            bool shouldLoop = action.SfxLoop || sfxId.EndsWith("_loop", StringComparison.OrdinalIgnoreCase);
            if (action.Type == "set_vfx" && !action.Enabled)
            {
                sfxController.StopLoop($"vfx_{action.VfxType}_{action.Target}", 0.25f);
            }
            else if (shouldLoop)
            {
                sfxController.PlayLoop($"vfx_{action.VfxType}_{action.Target}", sfxId, action.SfxVolume, 0.25f);
            }
            else
            {
                sfxController.PlayOneShot(sfxId, action.SfxVolume);
            }
        }

        private void ApplyAction(BeatAction action, float elapsed, ref float waterLevel)
        {
            float tNorm = action.DurationS > 0.001f ? Mathf.Clamp01(elapsed / action.DurationS) : 1f;
            float eased = PopInAnimator.EaseInOutCubic(tNorm);

            switch (action.Type)
            {
                case "spawn_asset":
                case "pop_in":
                {
                    var go = GetOrCreateActor(action);
                    go.SetActive(true);
                    Vector3 targetPos = Storyboard.ToVector3(action.Position, go.transform.localPosition);
                    Vector3 targetRot = Storyboard.ToVector3(action.Rotation, go.transform.localEulerAngles);
                    Vector3 targetScale = Storyboard.ToVector3(action.Scale, _baseScales.TryGetValue(action.Target, out var bs) ? bs : Vector3.one);
                    _baseScales[action.Target] = targetScale;

                    go.transform.localPosition = targetPos;
                    go.transform.localEulerAngles = targetRot;
                    go.transform.localScale = action.Type == "pop_in"
                        ? PopInAnimator.EvaluatePopScale(targetScale, elapsed, action.DurationS)
                        : targetScale;
                    ApplyAppearance(go, action.MaterialId, action.ColorHex);
                    break;
                }

                case "move_to":
                {
                    if (_actors.TryGetValue(action.Target, out var go))
                    {
                        Vector3 dest = Storyboard.ToVector3(action.Position, go.transform.localPosition);
                        go.transform.localPosition = Vector3.Lerp(go.transform.localPosition, dest, eased);
                    }
                    break;
                }

                case "rotate_to":
                {
                    if (_actors.TryGetValue(action.Target, out var go))
                    {
                        Quaternion dest = Quaternion.Euler(Storyboard.ToVector3(action.Rotation, go.transform.localEulerAngles));
                        go.transform.localRotation = Quaternion.Slerp(go.transform.localRotation, dest, eased);
                    }
                    break;
                }

                case "spin":
                {
                    _spinAxes[action.Target] = Storyboard.ToVector3(action.SpinAxis, Vector3.forward);
                    _spinDps[action.Target] = action.Enabled ? action.SpinDps : 0f;
                    break;
                }

                case "hide":
                {
                    if (_actors.TryGetValue(action.Target, out var go))
                    {
                        go.SetActive(false);
                    }
                    break;
                }

                case "set_material":
                {
                    if (_actors.TryGetValue(action.Target, out var go))
                    {
                        ApplyAppearance(go, action.MaterialId, action.ColorHex);
                    }
                    break;
                }

                case "set_vfx":
                {
                    string vfxKey = $"{action.Target}_{action.VfxType}";
                    if (!_vfxObjects.TryGetValue(vfxKey, out var vfxGo) || vfxGo == null)
                    {
                        if (!action.Enabled) break;
                        Vector3 pos = Storyboard.ToVector3(action.Position, new Vector3(0f, 1.5f, 0f));
                        vfxGo = VfxFactory.CreateVfx(action.VfxType ?? "toxic_gas", actorRoot, pos, action.Intensity);
                        _vfxObjects[vfxKey] = vfxGo;
                    }
                    vfxGo.SetActive(action.Enabled);
                    break;
                }

                case "set_water_level":
                {
                    float dest = action.WaterLevel ?? 0f;
                    waterLevel = Mathf.Lerp(waterLevel, dest, eased);
                    break;
                }

                case "set_cutaway":
                {
                    if (cutawayController != null)
                    {
                        var plane = action.CutawayPlane != null && action.CutawayPlane.Length >= 4
                            ? new Vector4(action.CutawayPlane[0], action.CutawayPlane[1], action.CutawayPlane[2], action.CutawayPlane[3])
                            : new Vector4(0f, 0f, 1f, 0.8f);
                        cutawayController.SetCutaway(action.Enabled, plane);
                    }
                    break;
                }

                case "highlight":
                {
                    if (_actors.TryGetValue(action.Target, out var go))
                    {
                        var rend = go.GetComponentInChildren<Renderer>();
                        if (rend != null && rend.sharedMaterial != null && rend.sharedMaterial.HasProperty("_EmissionColor"))
                        {
                            rend.material.EnableKeyword("_EMISSION");
                            Color c = action.Enabled ? Storyboard.ToColor(action.ColorHex, Color.yellow) * 0.6f : Color.black;
                            rend.material.SetColor("_EmissionColor", c);
                        }
                    }
                    break;
                }
            }
        }

        private GameObject GetOrCreateActor(BeatAction action)
        {
            if (_actors.TryGetValue(action.Target, out var existing) && existing != null)
            {
                return existing;
            }

            // Try loading from Assets/SharedLibrary/Models or Resources fallback
            GameObject spawned = null;
            if (!string.IsNullOrWhiteSpace(action.AssetId))
            {
                var prefab = Resources.Load<GameObject>($"SharedLibrary/{action.AssetId}");
                if (prefab != null)
                {
                    spawned = Instantiate(prefab, actorRoot);
                }
            }

            if (spawned == null)
            {
                PrimitiveType pType = action.PrimitiveShape?.ToLowerInvariant() switch
                {
                    "cylinder" => PrimitiveType.Cylinder,
                    "sphere" => PrimitiveType.Sphere,
                    "capsule" => PrimitiveType.Capsule,
                    "plane" => PrimitiveType.Plane,
                    _ => PrimitiveType.Cube
                };
                spawned = GameObject.CreatePrimitive(pType);
                spawned.transform.SetParent(actorRoot, false);
                var col = spawned.GetComponent<Collider>();
                if (col != null) DestroyImmediate(col);
            }

            spawned.name = string.IsNullOrWhiteSpace(action.Target) ? "Actor" : action.Target;
            _actors[action.Target] = spawned;
            _baseScales[action.Target] = Storyboard.ToVector3(action.Scale, Vector3.one);
            return spawned;
        }

        private static Material LoadMaterialFromLibrary(string materialId)
        {
            if (string.IsNullOrWhiteSpace(materialId)) return null;
#if UNITY_EDITOR
            string matPath = $"Assets/SharedLibrary/Materials/{materialId}/{materialId}.mat";
            return UnityEditor.AssetDatabase.LoadAssetAtPath<Material>(matPath);
#else
            return null;
#endif
        }

        private static Material CreateFallbackMaterial(Color color, float smoothness = 0.25f)
        {
            Shader s = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
            var m = new Material(s);
            m.color = color;
            if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", color);
            if (m.HasProperty("_Smoothness")) m.SetFloat("_Smoothness", smoothness);
            return m;
        }

        private static void ApplyAppearance(GameObject go, string materialId, string colorHex)
        {
            var rends = go.GetComponentsInChildren<Renderer>();
            if (rends.Length == 0) return;

            var libMat = LoadMaterialFromLibrary(materialId);
            if (libMat != null)
            {
                foreach (var r in rends) r.sharedMaterial = libMat;
                return;
            }

            if (!string.IsNullOrWhiteSpace(colorHex))
            {
                var c = Storyboard.ToColor(colorHex, Color.gray);
                var mat = CreateFallbackMaterial(c);
                foreach (var r in rends) r.sharedMaterial = mat;
            }
        }
    }
}
