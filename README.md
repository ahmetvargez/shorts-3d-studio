# Shorts 3D Studio

Turn any science, engineering, or DIY idea (e.g., *"You build a bunker → the air turns toxic → add an exhaust fan → rain pours in → add a rain hood and sump drain"*) into a **1080×1920 vertical video** for **TikTok, Instagram Reels, and YouTube Shorts** — complete with:

- **Audio-first beat sync**: Voiceover is generated *first* so exact millisecond word and beat timestamps drive every 3D animation, camera cut, SFX cue, and subtitle.
- **Unity 6 URP Scene Director + Unity Recorder**: Declarative C# director (`unity-package/`), built-in procedural VFX (`toxic_gas`, `rain`, `airflow`, `sparks`, `warning_glow`), cutaway cross-section shader, rising/draining `WaterVolume`, and constant-FPS `1080×1920` recording **with Unity SFX audio capture (`PreserveAudio = true`)**.
- **Common CC0 3D Asset, PBR Material & SFX Library MCP (`shorts-assets-mcp`)**: Searches & caches Poly Haven (models/textures/HDRIs), ambientCG (2,000+ PBR materials), custom Blender MCP `.glb` exports, and **10 bundled procedural CC0 WAV sound effects** (`pop`, `whoosh`, `thud_concrete`, `alarm_toxic`, `toxic_hiss_loop`, `fan_hum_loop`, `rain_storm_loop`, `water_drain_loop`, `spark_zap`, `success_chime`).
- **Speech, Subtitles & FFmpeg Compositor MCP (`shorts-media-mcp`)**: Pluggable TTS (`edge` free default with native `WordBoundary` timestamps, `elevenlabs`, `openai`, optional `kokoro`), bold word-highlighted `.ass` karaoke subtitles in the 9:16 safe zone, and FFmpeg multi-track compositing (Unity SFX + voiceover + optional BGM).
- **Dual Workflow**: Works interactively in **Antigravity** (via MCP servers + `skills/shorts-3d-director/SKILL.md`) AND automatically from the CLI via **OpenRouter** (`shorts-studio generate "..."`).

---

## Architecture

```text
User Idea → Antigravity OR OpenRouter CLI (`shorts-studio`)
              ├── shorts-media-mcp  → TTS + exact beat/word timestamps + captions.ass
              ├── shorts-assets-mcp → Local catalog → Poly Haven / ambientCG / Starter SFX
              ├── mcp-for-blender   → Optional custom 3D prop modeling → GLB export
              └── unity-mcp         → Unity 6 URP ShortsDirector → beat previews + raw_video.mp4 (with SFX)
                                    → shorts-media-mcp FFmpeg mux → final_1080x1920.mp4
```

---

## Quick Start (Python / Offline Preview)

Requires **Python 3.12+**, **[uv](https://docs.astral.sh/uv/)**, and **FFmpeg** (with `libass` / DejaVu fonts).

```bash
git clone https://github.com/ahmetvargez/shorts-3d-studio.git
cd shorts-3d-studio
cp .env.example .env

# Install workspace + dev tools
uv sync --extra dev

# Seed 10 procedural CC0 SFX WAVs (add --online to also fetch starter Poly Haven PBR materials)
uv run shorts-studio seed --online

# End-to-end test using the bunker demo (no Unity needed with --simulate-render)
uv run shorts-studio run-storyboard examples/bunker_demo/storyboard.json --simulate-render
# Output: output/bunker_demo/final_1080x1920.mp4
```

Generate a brand-new story from an idea via OpenRouter (set `OPENROUTER_API_KEY` in `.env`):

```bash
uv run shorts-studio generate "If you seal a tiny cabin with no vapor barrier, condensation rots the walls..." --simulate-render
```

---

## Local PC Setup: Unity 6 URP + Blender MCP

### 1. Unity 6 Project Setup
1. Create a **Unity 6 URP (3D)** project in Unity Hub.
2. Open **Window → Package Manager**:
   - Click **+ → Add package from disk...** and select `shorts-3d-studio/unity-package/package.json`.
   - Install `com.unity.cloud.gltfast` (for importing `.glb`/`.gltf` models from Poly Haven & Blender).
   - Install **`CoplayDev/unity-mcp`** via Git URL: `https://github.com/CoplayDev/unity-mcp.git?path=/MCPForUnity#main`.
   - *(Optional)* Under the `Shorts 3D Studio Director` package, click **Samples → Import Starter SFX Pack**.
3. Set `UNITY_PROJECT_PATH=/path/to/YourUnityShortsProject` in `.env`.
4. Sync your shared library (models, PBR textures, HDRIs, SFX WAVs) into Unity:
   ```bash
   uv run shorts-studio sync-unity
   ```
5. In Unity, run the menu items (manually or via `unity-mcp` `execute_menu_item`):
   - `ShortsStudio/4. Import SharedLibrary Materials & SFX`
   - `ShortsStudio/1. Build Scene From Storyboard`
   - `ShortsStudio/2. Capture Beat Previews` (check `renders/<project_id>/previews/*.png`)
   - `ShortsStudio/3. Record Vertical 1080x1920 MP4` (records `raw_video.mp4` **with Unity SFX audio**!)
6. Finish with voiceover + word-highlighted subtitles:
   ```bash
   uv run shorts-studio run-storyboard examples/bunker_demo/storyboard.json \
     --raw-video /path/to/YourUnityShortsProject/renders/bunker_demo/raw_video.mp4
   ```

### 2. Blender MCP Setup (Custom Props)
1. Install [Blender 3.6+](https://www.blender.org/).
2. Install the addon: `uvx mcp-for-blender install-addon` and enable **Interface: MCP for Blender** in Blender Preferences.
3. Start the MCP socket server inside Blender's 3D Viewport sidebar (`N → MCP for Blender`).
4. When generating custom props, use `blender/export_to_library.py` to normalize scale (`1u = 1m`), set bottom-center pivot, and export Y-up `.glb` into `library/models/`, then register via `shorts-assets.register_custom_asset`.

### 3. Antigravity MCP Configuration
Copy `configs/mcp_config.antigravity.json` into your Antigravity MCP configuration, replacing `/ABSOLUTE/PATH/TO/shorts-3d-studio` with your local clone path. You can then follow `skills/shorts-3d-director/SKILL.md` to brainstorm, inspect beat preview screenshots, tweak Unity scenes, and render videos interactively.

---

## Using Audio Sound Effects (SFX) in Unity

Every `Beat` and `BeatAction` supports audio cues:
- `sfx_cue` (one-shot at beat start, e.g. `"thud_concrete"`, `"alarm_toxic"`, `"success_chime"`)
- `sfx_loop` (smoothly crossfaded ambient loop for the beat, e.g. `"toxic_hiss_loop"`, `"fan_hum_loop"`, `"rain_storm_loop"`, `"water_drain_loop"`)
- `sfx_volume` (`0.0` to `1.0`)
- Action-level auto-SFX: `pop_in` automatically plays `"pop"`, `set_vfx` automatically triggers the matching loop (`toxic_gas` → `toxic_hiss_loop`, `rain` → `rain_storm_loop`, `airflow` → `fan_hum_loop`, `sparks` → `spark_zap`, `warning_glow` → `alarm_toxic`).

Unity's `VerticalRecorderRunner` sets `movie.AudioInputSettings.PreserveAudio = true`, so all SFX played by `SfxController` are baked cleanly into `raw_video.mp4` and mixed with the voiceover and optional BGM during final FFmpeg compositing (`--sfx-volume 0.42`).

### Auto-Generating Missing SFX (4-Tier Fallback)
If a storyboard requests an SFX ID that isn't in `library/sfx/` yet (e.g. `steel_hatch_slam` or `glass_shatter`), `shorts-assets-mcp` (`get_or_create_sfx` / `ensure_storyboard_sfx`) and `shorts-studio run-storyboard` resolve it automatically and cache it in `library/sfx/` + Unity:
1. **Local Cache**: Reuses `library/sfx/<sfx_id>.wav` immediately if already generated/downloaded.
2. **ElevenLabs Sound Effects API** *(optional `ELEVENLABS_API_KEY`)*: Calls `/v1/sound-generation` for realistic custom foley and loops (automatically uses `eleven_text_to_sound_v2` when `loopable=true`).
3. **Freesound CC0 API** *(optional free `FREESOUND_API_KEY`)*: Downloads real Creative Commons 0 preview recordings and normalizes them to 44.1 kHz WAV.
4. **Zero-Key Procedural Synthesizer Fallback** *(always free/offline)*: Synthesizes a custom WAV matching the inferred acoustic archetype (`shatter`, `explosion`, `impact`, `water`, `wind`, `motor`, `electric`, `alarm`, `chime`, or generic foley) so no cue is ever silent.

You can also drop custom `.wav` files directly into `library/sfx/<my_sound>.wav` (end looping files with `_loop.wav`), register them with `register_custom_asset`, and run `shorts-studio sync-unity`.

---

## Attribution & Licenses
- Code: MIT License.
- Starter SFX Pack (`unity-package/Samples~/StarterSFX/`): procedurally generated in-repo (**CC0**).
- External assets fetched at runtime:
  - Powered by **[Poly Haven](https://polyhaven.com)** (CC0 models, PBR textures, and HDRIs — no API key required).
  - **[ambientCG](https://ambientcg.com)** (CC0 PBR materials).
