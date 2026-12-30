"""4-tier on-demand SFX resolver: Local Cache -> ElevenLabs SFX -> Freesound CC0 -> Procedural Synth."""

from __future__ import annotations

import os
import re
import subprocess
import wave
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from assets_mcp import catalog, sfx_synth
from common.models import AssetCatalogEntry, Storyboard

ELEVENLABS_SFX_URL = "https://api.elevenlabs.io/v1/sound-generation"
FREESOUND_SEARCH_URL = "https://freesound.org/apiv2/search/text/"

_VFX_DEFAULT_SFX: dict[str, str] = {
    "toxic_gas": "toxic_hiss_loop",
    "rain": "rain_storm_loop",
    "airflow": "fan_hum_loop",
    "sparks": "spark_zap",
    "warning_glow": "alarm_toxic",
}


def _normalize_sfx_id(sfx_id: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", sfx_id.strip().lower()).strip("_")
    return cleaned or "custom_sfx"


def _apply_loop_crossfade_wav(wav_path: Path, fade_s: float = 0.14) -> float:
    """Apply a smooth loop crossfade to a 16-bit mono PCM WAV in-place and return duration."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())

    if nch != 1:
        return round(len(raw) / float(2 * nch * sr), 3)

    samples = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    n = min(int(fade_s * sr), len(samples) // 4)
    if n > 1:
        w = np.linspace(0.0, 1.0, n)
        out = samples.copy()
        out[:n] = samples[:n] * w + samples[-n:] * (1.0 - w)
        samples = out[:-n]
        pcm = np.clip(samples * 32767.0, -32768, 32767).astype("<i2")
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())
    return round(len(samples) / float(sr), 3)


def _ffmpeg_to_mono_44k_wav(src: Path, dst: Path, apply_loop_fade: bool = False) -> float:
    """Convert any audio format (MP3/OGG/WAV) to 44.1 kHz 16-bit mono PCM WAV via FFmpeg."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-ar",
            "44100",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(dst),
        ],
        capture_output=True,
        check=True,
    )
    if apply_loop_fade:
        return _apply_loop_crossfade_wav(dst)
    with wave.open(str(dst), "rb") as wf:
        return round(wf.getnframes() / float(wf.getframerate()), 3)


async def _generate_elevenlabs_sfx(
    prompt: str,
    out_wav: Path,
    duration_s: float | None = None,
    loopable: bool = False,
    client: httpx.AsyncClient | None = None,
) -> tuple[float, str]:
    """Generate a sound effect via ElevenLabs `/v1/sound-generation` API."""
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY is not set.")

    # ElevenLabs documents that seamless `loop: true` requires eleven_text_to_sound_v2.
    model_id = (
        "eleven_text_to_sound_v2"
        if loopable
        else os.environ.get("ELEVENLABS_SFX_MODEL", "eleven_text_to_sound_v3").strip() or "eleven_text_to_sound_v3"
    )
    body: dict[str, Any] = {
        "text": prompt,
        "loop": bool(loopable),
        "prompt_influence": 0.35,
        "model_id": model_id,
    }
    if duration_s is not None:
        body["duration_seconds"] = round(max(0.5, min(30.0, float(duration_s))), 2)

    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=60.0)
    assert client is not None
    try:
        resp = await client.post(
            ELEVENLABS_SFX_URL,
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": api_key, "Content-Type": "application/json"},
            json=body,
        )
        resp.raise_for_status()
        audio_bytes = resp.content
    finally:
        if owns_client:
            await client.aclose()

    tmp_mp3 = out_wav.with_suffix(".elevenlabs.mp3")
    tmp_mp3.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp3.write_bytes(audio_bytes)
    try:
        dur = _ffmpeg_to_mono_44k_wav(tmp_mp3, out_wav, apply_loop_fade=False)
    finally:
        tmp_mp3.unlink(missing_ok=True)
    return dur, model_id


async def _fetch_freesound_cc0_sfx(
    prompt: str,
    out_wav: Path,
    loopable: bool = False,
    client: httpx.AsyncClient | None = None,
) -> tuple[float, dict[str, Any]]:
    """Search Freesound API v2 for a CC0 sound effect and download its high-quality preview."""
    api_key = os.environ.get("FREESOUND_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("FREESOUND_API_KEY is not set.")

    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=45.0)
    assert client is not None
    try:
        resp = await client.get(
            FREESOUND_SEARCH_URL,
            params={
                "query": prompt,
                "filter": 'license:"Creative Commons 0" duration:[0.1 TO 15.0]',
                "fields": "id,name,tags,duration,license,previews",
                "page_size": 5,
                "token": api_key,
            },
        )
        resp.raise_for_status()
        results = resp.json().get("results", []) or []
        chosen = None
        dl_url = ""
        ext = ".mp3"
        for item in results:
            previews = item.get("previews") or {}
            if previews.get("preview-hq-mp3"):
                chosen = item
                dl_url = previews["preview-hq-mp3"]
                ext = ".mp3"
                break
            if previews.get("preview-hq-ogg"):
                chosen = item
                dl_url = previews["preview-hq-ogg"]
                ext = ".ogg"
                break
        if chosen is None or not dl_url:
            raise LookupError(f"No downloadable CC0 Freesound result found for '{prompt}'.")

        dl_resp = await client.get(dl_url)
        dl_resp.raise_for_status()
        audio_bytes = dl_resp.content
    finally:
        if owns_client:
            await client.aclose()

    tmp_audio = out_wav.with_suffix(f".freesound{ext}")
    tmp_audio.parent.mkdir(parents=True, exist_ok=True)
    tmp_audio.write_bytes(audio_bytes)
    try:
        dur = _ffmpeg_to_mono_44k_wav(tmp_audio, out_wav, apply_loop_fade=loopable)
    finally:
        tmp_audio.unlink(missing_ok=True)
    return dur, {
        "freesound_id": chosen.get("id"),
        "freesound_name": chosen.get("name"),
        "freesound_license": chosen.get("license", "Creative Commons 0"),
    }


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return round(wf.getnframes() / float(wf.getframerate()), 3)


async def resolve_or_generate_sfx(
    sfx_id: str,
    prompt: str = "",
    duration_s: float | None = None,
    loopable: bool | None = None,
    backend: str = "auto",
    base_dir: Path | None = None,
    sync_unity: bool = True,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Resolve an SFX via 4 tiers: Local Cache -> ElevenLabs -> Freesound CC0 -> Procedural Synth."""
    norm_id = _normalize_sfx_id(sfx_id)
    is_loop = loopable if loopable is not None else norm_id.endswith("_loop")
    effective_prompt = prompt.strip() or norm_id.replace("_", " ")
    chosen_backend = backend.strip().lower() or "auto"
    if chosen_backend not in ("auto", "elevenlabs", "freesound", "procedural"):
        raise ValueError(
            f"Unknown SFX backend '{backend}'. Supported: ['auto', 'elevenlabs', 'freesound', 'procedural']"
        )

    sfx_dir = catalog.asset_folder_for_kind("sfx", base_dir)
    out_wav = sfx_dir / f"{norm_id}.wav"
    warnings: list[str] = []

    # Tier 1: Local cache hit
    if out_wav.exists():
        dur = _wav_duration(out_wav)
        existing_hits = [e for e in catalog.search_entries(kind="sfx", base_dir=base_dir) if e.id == norm_id]
        if existing_hits:
            entry = existing_hits[0]
            if sync_unity:
                catalog.sync_entry_to_unity(entry)
        else:
            entry = catalog.upsert_entry(
                AssetCatalogEntry(
                    id=norm_id,
                    name=norm_id.replace("_", " ").title(),
                    kind="sfx",
                    source="local_cache",
                    license="CC0",
                    tags=["sfx", *norm_id.split("_")],
                    local_path=str(out_wav),
                    duration_s=dur,
                    loopable=is_loop,
                ),
                base_dir=base_dir,
                sync_unity=sync_unity,
            )
        return {**entry.model_dump(), "resolved_via": "local_cache", "warnings": warnings}

    # Tier 2: ElevenLabs Sound Effects API
    if chosen_backend in ("auto", "elevenlabs"):
        has_key = bool(os.environ.get("ELEVENLABS_API_KEY", "").strip())
        if has_key:
            try:
                dur, model_id = await _generate_elevenlabs_sfx(
                    prompt=effective_prompt,
                    out_wav=out_wav,
                    duration_s=duration_s,
                    loopable=is_loop,
                    client=client,
                )
                entry = catalog.upsert_entry(
                    AssetCatalogEntry(
                        id=norm_id,
                        name=norm_id.replace("_", " ").title(),
                        kind="sfx",
                        source="elevenlabs_sfx",
                        license="Royalty-Free (ElevenLabs)",
                        tags=["sfx", "ai_generated", *norm_id.split("_")],
                        local_path=str(out_wav),
                        duration_s=dur,
                        loopable=is_loop,
                        metadata={"prompt": effective_prompt, "model_id": model_id},
                    ),
                    base_dir=base_dir,
                    sync_unity=sync_unity,
                )
                return {**entry.model_dump(), "resolved_via": "elevenlabs", "warnings": warnings}
            except Exception as exc:
                if chosen_backend == "elevenlabs":
                    raise
                warnings.append(f"elevenlabs failed: {exc}")
        elif chosen_backend == "elevenlabs":
            raise RuntimeError("ELEVENLABS_API_KEY is not set.")

    # Tier 3: Freesound CC0 API
    if chosen_backend in ("auto", "freesound"):
        has_key = bool(os.environ.get("FREESOUND_API_KEY", "").strip())
        if has_key:
            try:
                dur, fs_meta = await _fetch_freesound_cc0_sfx(
                    prompt=effective_prompt,
                    out_wav=out_wav,
                    loopable=is_loop,
                    client=client,
                )
                entry = catalog.upsert_entry(
                    AssetCatalogEntry(
                        id=norm_id,
                        name=norm_id.replace("_", " ").title(),
                        kind="sfx",
                        source="freesound_cc0",
                        license="CC0",
                        tags=["sfx", "freesound", *norm_id.split("_")],
                        local_path=str(out_wav),
                        duration_s=dur,
                        loopable=is_loop,
                        metadata={"prompt": effective_prompt, **fs_meta},
                    ),
                    base_dir=base_dir,
                    sync_unity=sync_unity,
                )
                return {**entry.model_dump(), "resolved_via": "freesound_cc0", "warnings": warnings}
            except Exception as exc:
                if chosen_backend == "freesound":
                    raise
                warnings.append(f"freesound failed: {exc}")
        elif chosen_backend == "freesound":
            raise RuntimeError("FREESOUND_API_KEY is not set.")

    # Tier 4: Zero-key procedural synthesizer fallback (always works offline)
    synth_info = sfx_synth.synthesize_custom_sfx(
        sfx_id=norm_id,
        prompt=effective_prompt,
        out_wav=out_wav,
        duration_s=duration_s,
        loopable=is_loop,
    )
    entry = catalog.upsert_entry(
        AssetCatalogEntry(
            id=norm_id,
            name=norm_id.replace("_", " ").title(),
            kind="sfx",
            source="procedural_custom",
            license="CC0",
            tags=["sfx", "procedural", synth_info["archetype"], *norm_id.split("_")],
            local_path=str(out_wav),
            duration_s=synth_info["duration_s"],
            loopable=synth_info["loopable"],
            metadata={"prompt": effective_prompt, "archetype": synth_info["archetype"]},
        ),
        base_dir=base_dir,
        sync_unity=sync_unity,
    )
    return {**entry.model_dump(), "resolved_via": "procedural_fallback", "warnings": warnings}


def _collect_storyboard_sfx_specs(sb: Storyboard) -> dict[str, tuple[str, bool]]:
    """Collect every SFX ID referenced in a storyboard along with a descriptive prompt and loop flag."""
    specs: dict[str, tuple[str, bool]] = {}

    def _add(raw_id: str | None, context: str, force_loop: bool = False) -> None:
        if not raw_id or not raw_id.strip():
            return
        norm_id = _normalize_sfx_id(raw_id)
        is_loop = force_loop or norm_id.endswith("_loop")
        if norm_id not in specs:
            base = norm_id.replace("_", " ")
            prompt = f"{base}. {context}".strip() if context else base
            specs[norm_id] = (prompt, is_loop)
        elif is_loop and not specs[norm_id][1]:
            specs[norm_id] = (specs[norm_id][0], True)

    for sfx_id in sb.sfx_required:
        _add(sfx_id, sb.title)

    for beat in sb.beats:
        ctx = f"{beat.title}: {beat.narration}".strip(": ")
        _add(beat.sfx_cue, ctx, force_loop=False)
        _add(beat.sfx_loop, ctx, force_loop=True)
        for act in beat.actions:
            if act.sfx_id:
                _add(act.sfx_id, f"{ctx} ({act.target})", force_loop=act.sfx_loop)
            elif act.type == "pop_in":
                _add("pop", "UI asset pop in", force_loop=False)
            elif act.type == "set_vfx" and act.enabled and act.vfx_type in _VFX_DEFAULT_SFX:
                default_id = _VFX_DEFAULT_SFX[act.vfx_type]
                _add(default_id, ctx, force_loop=default_id.endswith("_loop"))

    return specs


async def ensure_storyboard_sfx(
    storyboard_path: Path,
    backend: str = "auto",
    base_dir: Path | None = None,
    sync_unity: bool = True,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Ensure every SFX referenced in a storyboard exists (caching or generating missing ones)."""
    sb = Storyboard.model_validate_json(storyboard_path.read_text(encoding="utf-8"))
    specs = _collect_storyboard_sfx_specs(sb)

    items: list[dict[str, Any]] = []
    cached = 0
    generated = 0

    for sfx_id, (prompt, is_loop) in sorted(specs.items()):
        res = await resolve_or_generate_sfx(
            sfx_id=sfx_id,
            prompt=prompt,
            loopable=is_loop,
            backend=backend,
            base_dir=base_dir,
            sync_unity=sync_unity,
            client=client,
        )
        if res["resolved_via"] == "local_cache":
            cached += 1
        else:
            generated += 1
        items.append(res)

    return {
        "project_id": sb.project_id,
        "total": len(items),
        "cached": cached,
        "generated": generated,
        "items": items,
    }
