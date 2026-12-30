using System;
using System.Collections.Generic;
using UnityEngine;

namespace ShortsStudio.Runtime
{
    [Serializable]
    public class SfxEntry
    {
        public string id;
        public AudioClip clip;
        public bool loopByDefault;
        [Range(0f, 1f)] public float defaultVolume = 0.7f;
    }

    /// <summary>
    /// Reusable ScriptableObject holding all CC0/custom AudioClips mapped by SFX ID.
    /// Populated automatically by LibraryImporter from Assets/SharedLibrary/Audio/SFX/.
    /// </summary>
    [CreateAssetMenu(fileName = "SfxLibrary", menuName = "Shorts Studio/SFX Library")]
    public class SfxLibraryAsset : ScriptableObject
    {
        public List<SfxEntry> entries = new List<SfxEntry>();

        private Dictionary<string, SfxEntry> _lookup;

        public void RebuildLookup()
        {
            _lookup = new Dictionary<string, SfxEntry>(StringComparer.OrdinalIgnoreCase);
            foreach (var entry in entries)
            {
                if (entry != null && !string.IsNullOrWhiteSpace(entry.id) && entry.clip != null)
                {
                    _lookup[entry.id.Trim()] = entry;
                }
            }
        }

        public bool TryGet(string sfxId, out SfxEntry entry)
        {
            entry = null;
            if (string.IsNullOrWhiteSpace(sfxId)) return false;
            if (_lookup == null || _lookup.Count != entries.Count)
            {
                RebuildLookup();
            }
            return _lookup.TryGetValue(sfxId.Trim(), out entry);
        }

        public void Upsert(string sfxId, AudioClip clip, bool loopByDefault, float defaultVolume = 0.7f)
        {
            var existing = entries.Find(e => string.Equals(e.id, sfxId, StringComparison.OrdinalIgnoreCase));
            if (existing != null)
            {
                existing.clip = clip;
                existing.loopByDefault = loopByDefault;
                existing.defaultVolume = defaultVolume;
            }
            else
            {
                entries.Add(new SfxEntry
                {
                    id = sfxId,
                    clip = clip,
                    loopByDefault = loopByDefault,
                    defaultVolume = defaultVolume
                });
            }
            _lookup = null;
        }
    }
}
