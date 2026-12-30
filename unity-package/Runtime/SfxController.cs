using System.Collections.Generic;
using UnityEngine;

namespace ShortsStudio.Runtime
{
    /// <summary>
    /// Pooled one-shot + looping ambient/VFX audio controller captured automatically by Unity Recorder.
    /// </summary>
    public class SfxController : MonoBehaviour
    {
        public SfxLibraryAsset library;
        [Range(0f, 1.5f)] public float masterVolume = 0.85f;
        [Range(0f, 0.2f)] public float oneShotPitchJitter = 0.04f;
        public int oneShotPoolSize = 8;

        private readonly List<AudioSource> _pool = new List<AudioSource>();
        private readonly Dictionary<string, LoopingVoice> _loops = new Dictionary<string, LoopingVoice>();
        private int _poolCursor;

        private class LoopingVoice
        {
            public AudioSource Source;
            public float TargetVolume;
            public float FadeSpeed;
            public bool Stopping;
        }

        private void Awake()
        {
            EnsurePool();
        }

        public void EnsurePool()
        {
            while (_pool.Count < Mathf.Max(2, oneShotPoolSize))
            {
                var go = new GameObject($"SFX_OneShot_{_pool.Count}");
                go.transform.SetParent(transform, false);
                var src = go.AddComponent<AudioSource>();
                src.playOnAwake = false;
                src.spatialBlend = 0f;
                _pool.Add(src);
            }
        }

        public void PlayOneShot(string sfxId, float volume = 0.7f)
        {
            if (library == null || !library.TryGet(sfxId, out var entry) || entry.clip == null)
            {
                return;
            }
            EnsurePool();
            var src = _pool[_poolCursor % _pool.Count];
            _poolCursor++;

            src.clip = entry.clip;
            src.loop = false;
            src.pitch = 1f + Random.Range(-oneShotPitchJitter, oneShotPitchJitter);
            src.volume = Mathf.Clamp01(volume * entry.defaultVolume * masterVolume);
            src.Play();
        }

        public void PlayLoop(string key, string sfxId, float volume = 0.6f, float fadeDuration = 0.25f)
        {
            if (library == null || !library.TryGet(sfxId, out var entry) || entry.clip == null)
            {
                return;
            }

            if (_loops.TryGetValue(key, out var existing))
            {
                existing.TargetVolume = Mathf.Clamp01(volume * entry.defaultVolume * masterVolume);
                existing.FadeSpeed = 1f / Mathf.Max(0.05f, fadeDuration);
                existing.Stopping = false;
                if (!existing.Source.isPlaying || existing.Source.clip != entry.clip)
                {
                    existing.Source.clip = entry.clip;
                    existing.Source.loop = true;
                    existing.Source.Play();
                }
                return;
            }

            var go = new GameObject($"SFX_Loop_{key}");
            go.transform.SetParent(transform, false);
            var src = go.AddComponent<AudioSource>();
            src.clip = entry.clip;
            src.loop = true;
            src.playOnAwake = false;
            src.spatialBlend = 0f;
            src.volume = 0f;
            src.Play();

            _loops[key] = new LoopingVoice
            {
                Source = src,
                TargetVolume = Mathf.Clamp01(volume * entry.defaultVolume * masterVolume),
                FadeSpeed = 1f / Mathf.Max(0.05f, fadeDuration),
                Stopping = false
            };
        }

        public void StopLoop(string key, float fadeDuration = 0.25f)
        {
            if (_loops.TryGetValue(key, out var voice))
            {
                voice.TargetVolume = 0f;
                voice.FadeSpeed = 1f / Mathf.Max(0.05f, fadeDuration);
                voice.Stopping = true;
            }
        }

        public void StopAllLoops()
        {
            foreach (var kv in _loops)
            {
                if (kv.Value.Source != null)
                {
                    kv.Value.Source.Stop();
                    if (Application.isPlaying) Destroy(kv.Value.Source.gameObject);
                    else DestroyImmediate(kv.Value.Source.gameObject);
                }
            }
            _loops.Clear();
        }

        public void TickFades(float dt)
        {
            List<string> finished = null;
            foreach (var kv in _loops)
            {
                var v = kv.Value;
                if (v.Source == null) continue;
                v.Source.volume = Mathf.MoveTowards(v.Source.volume, v.TargetVolume, v.FadeSpeed * dt);
                if (v.Stopping && v.Source.volume <= 0.001f)
                {
                    v.Source.Stop();
                    finished ??= new List<string>();
                    finished.Add(kv.Key);
                }
            }
            if (finished != null)
            {
                foreach (var k in finished)
                {
                    var src = _loops[k].Source;
                    if (src != null)
                    {
                        if (Application.isPlaying) Destroy(src.gameObject);
                        else DestroyImmediate(src.gameObject);
                    }
                    _loops.Remove(k);
                }
            }
        }

        /// <summary>Auto-map common BeatAction/VFX types to starter CC0 SFX IDs.</summary>
        public static string DefaultSfxForAction(BeatAction action)
        {
            if (!string.IsNullOrWhiteSpace(action.SfxId)) return action.SfxId;
            if (action.Type == "pop_in") return "pop";
            if (action.Type == "set_vfx" && action.Enabled)
            {
                return action.VfxType switch
                {
                    "toxic_gas" => "toxic_hiss_loop",
                    "rain" => "rain_storm_loop",
                    "airflow" => "fan_hum_loop",
                    "sparks" => "spark_zap",
                    "warning_glow" => "alarm_toxic",
                    _ => null
                };
            }
            return null;
        }
    }
}
