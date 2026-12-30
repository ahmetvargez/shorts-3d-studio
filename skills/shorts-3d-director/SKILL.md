---
name: shorts-3d-director
description: End-to-end multi-MCP workflow to turn a science/DIY idea into a 1080x1920 vertical 3D explainer video with Unity, Blender MCP, CC0 assets, Unity SFX, neural voiceover, and word-highlighted subtitles.
---

# Shorts 3D Director Workflow

Use this 7-stage protocol when the user asks to create a vertical 3D explainer short (TikTok / Instagram Reels / YouTube Shorts).

## Connected MCP Servers
1. **`shorts-assets`** (`shorts-assets-mcp`): local CC0 catalog, Poly Haven API, ambientCG API, procedural starter SFX generator, custom Blender asset registration.
2. **`shorts-media`** (`shorts-media-mcp`): audio-first TTS (`edge`, `elevenlabs`, `openai`, `kokoro`), word-highlighted `.ass`/`.srt` captions, simulated preview renderer, FFmpeg compositor.
3. **`blender`** (`mcp-for-blender`): custom 3D modeling & GLB export via `blender/export_to_library.py`.
4. **`unity`** (`CoplayDev/unity-mcp`): live Unity 6 URP Editor automation & visual inspection.

## 7-Stage Production Protocol

### 1. Storyboard Authoring
- Write a 5–7 beat escalating cause-and-effect story (Hook → Problem → Fix → New Problem → Fix → Payoff).
- Keep narration tight (10–16 words per beat, energetic tone).
- Save to `output/<project_id>/storyboard.json` matching `schemas/storyboard.schema.json`.
- Include built-in VFX (`toxic_gas`, `rain`, `airflow`, `sparks`, `warning_glow`), cutaway framing, camera presets, and **Unity SFX cues** (`sfx_cue` one-shots + `sfx_loop` ambient beds from `generate_starter_sfx`).

### 2. Audio-First Synthesis & Subtitles
- Call `shorts-media.synthesize_storyboard_audio(storyboard_path)`.
- Never guess durations before TTS runs — always drive Unity from `storyboard.timed.json`.
- Call `shorts-media.generate_subtitles(timed_storyboard_path)` to build `captions.ass` (9:16 safe zone, `MarginV=380`).

### 3. Shared Asset & SFX Fulfillment
- First call `shorts-assets.search_local_library(...)` to reuse existing models, materials, HDRIs, and SFX.
- Fetch missing PBR textures/models from `search_polyhaven`/`download_polyhaven_asset` or `search_ambientcg`/`download_ambientcg_material`.
- Call `shorts-assets.ensure_storyboard_sfx(storyboard_path)` to resolve all storyboard SFX automatically (Local Cache → ElevenLabs SFX → Freesound CC0 → Procedural Synthesizer), or call `shorts-assets.get_or_create_sfx(sfx_id, prompt, duration_s, loopable)` for individual custom cues.
- For hero custom props not on Poly Haven, model them in Blender MCP, normalize with `blender/export_to_library.py`, and call `shorts-assets.register_custom_asset(...)`.

### 4. Sync to Unity
- Run `shorts-studio sync-unity` (or copy assets to `Assets/SharedLibrary/` and `storyboard.timed.json` to `Assets/StreamingAssets/current_storyboard.json`).

### 5. Build Scene & Visually Inspect Beat Previews
- Via Unity MCP `execute_menu_item`:
  1. `ShortsStudio/4. Import SharedLibrary Materials & SFX`
  2. `ShortsStudio/1. Build Scene From Storyboard`
  3. `ShortsStudio/2. Capture Beat Previews`
- Visually inspect `renders/<project_id>/previews/beat_01..png`. Fix clipping, camera framing, or cutaway angles before recording.

### 6. Deterministic 1080×1920 Capture (with SFX Audio)
- Trigger `ShortsStudio/3. Record Vertical 1080x1920 MP4`.
- Unity Recorder runs at constant FPS with `PreserveAudio = true`, capturing all Unity `AudioSource` SFX directly inside `renders/<project_id>/raw_video.mp4`.

### 7. Final FFmpeg Composite & QA
- Call `shorts-media.compose_final_video(raw_video_path, voiceover_path, subtitles_ass_path, output_path, sfx_volume=0.42)`.
- Verify with `shorts-media.probe_media(output_path)`: confirm `1080x1920`, H.264 `yuv420p`, valid audio stream, and duration matching voiceover.
