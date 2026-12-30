using System.IO;
using Newtonsoft.Json.Linq;
using ShortsStudio.Runtime;
using UnityEditor;
using UnityEngine;

namespace ShortsStudio.Editor
{
    /// <summary>
    /// Auto-imports PBR material folders and CC0/custom SFX WAVs from Assets/SharedLibrary/.
    /// </summary>
    public static class LibraryImporter
    {
        private const string SharedMatRoot = "Assets/SharedLibrary/Materials";
        private const string SharedSfxRoot = "Assets/SharedLibrary/Audio/SFX";
        private const string SfxLibraryAssetPath = "Assets/SharedLibrary/Audio/SfxLibrary.asset";

        public static int ImportAllMaterials()
        {
            if (!Directory.Exists(SharedMatRoot))
            {
                Debug.Log($"[LibraryImporter] No materials folder yet at {SharedMatRoot}");
                return 0;
            }

            Shader urpLit = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
            int created = 0;

            foreach (string matDir in Directory.GetDirectories(SharedMatRoot))
            {
                string manifestPath = Path.Combine(matDir, "material_manifest.json");
                if (!File.Exists(manifestPath)) continue;

                var manifest = JObject.Parse(File.ReadAllText(manifestPath));
                string matId = manifest["id"]?.ToString() ?? Path.GetFileName(matDir);
                string assetPath = $"{matDir.Replace("\\", "/")}/{matId}.mat";

                var mat = AssetDatabase.LoadAssetAtPath<Material>(assetPath);
                if (mat == null)
                {
                    mat = new Material(urpLit) { name = matId };
                    AssetDatabase.CreateAsset(mat, assetPath);
                }

                string albedoFile = manifest["albedo"]?.ToString();
                if (!string.IsNullOrEmpty(albedoFile))
                {
                    var tex = AssetDatabase.LoadAssetAtPath<Texture2D>($"{matDir.Replace("\\", "/")}/{albedoFile}");
                    if (tex != null && mat.HasProperty("_BaseMap")) mat.SetTexture("_BaseMap", tex);
                }

                string normalFile = manifest["normal"]?.ToString();
                if (!string.IsNullOrEmpty(normalFile))
                {
                    string nPath = $"{matDir.Replace("\\", "/")}/{normalFile}";
                    var importer = AssetImporter.GetAtPath(nPath) as TextureImporter;
                    if (importer != null && importer.textureType != TextureImporterType.NormalMap)
                    {
                        importer.textureType = TextureImporterType.NormalMap;
                        importer.SaveAndReimport();
                    }
                    var nTex = AssetDatabase.LoadAssetAtPath<Texture2D>(nPath);
                    if (nTex != null && mat.HasProperty("_BumpMap"))
                    {
                        mat.SetTexture("_BumpMap", nTex);
                        mat.EnableKeyword("_NORMALMAP");
                    }
                }

                string packedFile = manifest["metallic_smoothness_packed"]?.ToString();
                if (!string.IsNullOrEmpty(packedFile))
                {
                    string pPath = $"{matDir.Replace("\\", "/")}/{packedFile}";
                    var mTex = AssetDatabase.LoadAssetAtPath<Texture2D>(pPath);
                    if (mTex != null && mat.HasProperty("_MetallicGlossMap"))
                    {
                        mat.SetTexture("_MetallicGlossMap", mTex);
                        mat.EnableKeyword("_METALLICSPECGLOSSMAP");
                        if (mat.HasProperty("_Smoothness")) mat.SetFloat("_Smoothness", 1f);
                    }
                }

                EditorUtility.SetDirty(mat);
                created++;
            }

            AssetDatabase.SaveAssets();
            Debug.Log($"[LibraryImporter] Imported/updated {created} URP materials.");
            return created;
        }

        public static SfxLibraryAsset ImportAllSfx()
        {
            Directory.CreateDirectory(Path.GetDirectoryName(SfxLibraryAssetPath));
            var lib = AssetDatabase.LoadAssetAtPath<SfxLibraryAsset>(SfxLibraryAssetPath);
            if (lib == null)
            {
                lib = ScriptableObject.CreateInstance<SfxLibraryAsset>();
                AssetDatabase.CreateAsset(lib, SfxLibraryAssetPath);
            }

            if (Directory.Exists(SharedSfxRoot))
            {
                foreach (string wav in Directory.GetFiles(SharedSfxRoot, "*.wav"))
                {
                    string assetPath = wav.Replace("\\", "/");
                    var clip = AssetDatabase.LoadAssetAtPath<AudioClip>(assetPath);
                    if (clip == null) continue;
                    string sfxId = Path.GetFileNameWithoutExtension(wav);
                    bool loopable = sfxId.EndsWith("_loop");
                    lib.Upsert(sfxId, clip, loopable, loopable ? 0.55f : 0.8f);
                }
            }

            EditorUtility.SetDirty(lib);
            AssetDatabase.SaveAssets();
            Debug.Log($"[LibraryImporter] SFX Library now has {lib.entries.Count} clips.");
            return lib;
        }
    }
}
