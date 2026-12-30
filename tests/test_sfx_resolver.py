"""Tests for 4-tier on-demand SFX resolver and custom procedural synthesizer."""

from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path

import httpx
import numpy as np

from assets_mcp import catalog, sfx_resolver
from common.models import Beat, BeatAction, Storyboard


def _make_sample_mp3_bytes(tmp_path: Path, freq_hz: int = 440, dur_s: float = 0.6) -> bytes:
    mp3_path = tmp_path / f"sample_{freq_hz}.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq_hz}:duration={dur_s}",
            "-c:a",
            "libmp3lame",
            "-ar",
            "44100",
            str(mp3_path),
        ],
        capture_output=True,
        check=True,
    )
    return mp3_path.read_bytes()


async def test_procedural_fallback_generates_distinct_custom_wavs(tmp_path: Path) -> None:
    lib_dir = tmp_path / "lib"
    cases = [
        ("glass_shatter", "window glass shattering sharply", False, "shatter"),
        ("heavy_metal_door_slam", "heavy steel bunker door slam", False, "impact"),
        ("generator_engine_loop", "diesel backup generator engine running", True, "motor"),
        ("laser_weld_zap", "bright electric welding arc zap", False, "electric"),
    ]
    hashes = set()
    for sfx_id, prompt, loopable, expected_archetype in cases:
        res = await sfx_resolver.resolve_or_generate_sfx(
            sfx_id=sfx_id,
            prompt=prompt,
            loopable=loopable,
            backend="procedural",
            base_dir=lib_dir,
            sync_unity=False,
        )
        assert res["resolved_via"] == "procedural_fallback"
        assert res["loopable"] is loopable
        assert res["metadata"]["archetype"] == expected_archetype
        wav_path = Path(res["local_path"])
        assert wav_path.exists()
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getframerate() == 44_100
            assert wf.getnchannels() == 1
            raw = wf.readframes(wf.getnframes())
            samples = np.frombuffer(raw, dtype="<i2")
            assert len(samples) > 1000
            assert np.max(np.abs(samples)) > 1000
            hashes.add(raw[:4000])

    assert len(hashes) == 4


async def test_local_cache_hit_skips_regeneration(tmp_path: Path) -> None:
    lib_dir = tmp_path / "lib"
    first = await sfx_resolver.resolve_or_generate_sfx(
        sfx_id="steel_hatch_slam",
        prompt="heavy steel hatch slamming shut",
        backend="procedural",
        base_dir=lib_dir,
        sync_unity=False,
    )
    assert first["resolved_via"] == "procedural_fallback"

    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Should not call network on cache hit: {request.url}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail_if_called)) as client:
        second = await sfx_resolver.resolve_or_generate_sfx(
            sfx_id="steel_hatch_slam",
            prompt="heavy steel hatch slamming shut",
            backend="auto",
            base_dir=lib_dir,
            sync_unity=False,
            client=client,
        )
    assert second["resolved_via"] == "local_cache"
    assert second["local_path"] == first["local_path"]


async def test_elevenlabs_sfx_tier_uses_v2_for_loops(tmp_path: Path, monkeypatch) -> None:
    lib_dir = tmp_path / "lib"
    mp3_bytes = _make_sample_mp3_bytes(tmp_path, freq_hz=520, dur_s=0.7)
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("xi-api-key")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, content=mp3_bytes, headers={"Content-Type": "audio/mpeg"})

    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-el-key")
    monkeypatch.delenv("FREESOUND_API_KEY", raising=False)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        res = await sfx_resolver.resolve_or_generate_sfx(
            sfx_id="underground_hum_loop",
            prompt="deep underground ventilation rumble",
            duration_s=2.0,
            loopable=True,
            backend="auto",
            base_dir=lib_dir,
            sync_unity=False,
            client=client,
        )

    assert res["resolved_via"] == "elevenlabs"
    assert res["source"] == "elevenlabs_sfx"
    assert captured["api_key"] == "test-el-key"
    assert "output_format=mp3_44100_128" in captured["url"]
    assert captured["body"]["loop"] is True
    assert captured["body"]["model_id"] == "eleven_text_to_sound_v2"
    assert captured["body"]["duration_seconds"] == 2.0
    assert Path(res["local_path"]).exists()


async def test_freesound_cc0_tier_downloads_and_registers(tmp_path: Path, monkeypatch) -> None:
    lib_dir = tmp_path / "lib"
    mp3_bytes = _make_sample_mp3_bytes(tmp_path, freq_hz=330, dur_s=0.8)
    captured_params: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if "freesound.org/apiv2/search/text/" in str(request.url):
            captured_params.update(dict(request.url.params))
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": 12345,
                            "name": "Bunker Hatch Slam",
                            "license": "http://creativecommons.org/publicdomain/zero/1.0/",
                            "previews": {"preview-hq-mp3": "https://cdn.freesound.example/hatch.mp3"},
                        }
                    ]
                },
            )
        return httpx.Response(200, content=mp3_bytes, headers={"Content-Type": "audio/mpeg"})

    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.setenv("FREESOUND_API_KEY", "test-fs-key")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        res = await sfx_resolver.resolve_or_generate_sfx(
            sfx_id="bunker_hatch_clang",
            prompt="heavy metal hatch clang",
            backend="auto",
            base_dir=lib_dir,
            sync_unity=False,
            client=client,
        )

    assert res["resolved_via"] == "freesound_cc0"
    assert "Creative Commons 0" in captured_params.get("filter", "")
    assert res["metadata"]["freesound_id"] == 12345
    assert Path(res["local_path"]).exists()
    hits = catalog.search_entries(query="bunker_hatch_clang", kind="sfx", base_dir=lib_dir)
    assert len(hits) == 1


async def test_auto_mode_falls_back_to_procedural_on_api_errors(tmp_path: Path, monkeypatch) -> None:
    lib_dir = tmp_path / "lib"

    def fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service unavailable")

    monkeypatch.setenv("ELEVENLABS_API_KEY", "bad-el-key")
    monkeypatch.setenv("FREESOUND_API_KEY", "bad-fs-key")

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail_handler)) as client:
        res = await sfx_resolver.resolve_or_generate_sfx(
            sfx_id="pipe_burst_spray",
            prompt="pressurized water pipe bursting and spraying",
            backend="auto",
            base_dir=lib_dir,
            sync_unity=False,
            client=client,
        )

    assert res["resolved_via"] == "procedural_fallback"
    assert len(res["warnings"]) == 2
    assert any("elevenlabs failed" in w for w in res["warnings"])
    assert any("freesound failed" in w for w in res["warnings"])
    assert Path(res["local_path"]).exists()


async def test_ensure_storyboard_sfx_generates_missing_custom_cues(tmp_path: Path) -> None:
    lib_dir = tmp_path / "lib"
    sb = Storyboard(
        project_id="custom_sfx_demo",
        title="Custom SFX Demo",
        sfx_required=["steel_hatch_slam"],
        beats=[
            Beat(
                id="b1",
                title="SLAM HATCH",
                narration="You slam the heavy steel bunker hatch shut.",
                sfx_cue="steel_hatch_slam",
                sfx_loop="generator_hum_loop",
                actions=[
                    BeatAction(type="pop_in", target="hatch"),
                    BeatAction(type="set_vfx", target="room", vfx_type="sparks", enabled=True),
                ],
            )
        ],
    )
    sb_file = tmp_path / "storyboard.json"
    sb_file.write_text(sb.model_dump_json(indent=2), encoding="utf-8")

    summary = await sfx_resolver.ensure_storyboard_sfx(
        storyboard_path=sb_file,
        backend="procedural",
        base_dir=lib_dir,
        sync_unity=False,
    )
    ids = {item["id"] for item in summary["items"]}
    assert {"steel_hatch_slam", "generator_hum_loop", "pop", "spark_zap"} <= ids
    assert summary["generated"] == 4
    assert summary["cached"] == 0

    # Second run hits cache for every single SFX
    summary2 = await sfx_resolver.ensure_storyboard_sfx(
        storyboard_path=sb_file,
        backend="auto",
        base_dir=lib_dir,
        sync_unity=False,
    )
    assert summary2["cached"] == 4
    assert summary2["generated"] == 0
