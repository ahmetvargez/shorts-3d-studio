"""Tests for MockTTSProvider, ASS/SRT karaoke subtitles, and FFmpeg video+SFX+subtitle compositing."""

from __future__ import annotations

from pathlib import Path

from assets_mcp import sfx_synth
from common.models import Beat, Storyboard
from media_mcp import compositor, subtitles
from media_mcp.tts.mock_provider import MockTTSProvider


async def test_mock_tts_subtitles_and_ffmpeg_composite(tmp_path: Path) -> None:
    sb = Storyboard(
        project_id="smoke_test",
        title="Smoke Test Bunker",
        beats=[
            Beat(
                id="b1",
                title="BUILD BUNKER",
                narration="Build a concrete bunker fast.",
                pause_after_s=0.15,
                sfx_cue="thud_concrete",
            ),
            Beat(
                id="b2",
                title="ADD FAN",
                narration="Add a spinning exhaust fan.",
                pause_after_s=0.2,
                sfx_cue="pop",
                sfx_loop="fan_hum_loop",
            ),
        ],
    )

    tts = MockTTSProvider()
    wavs = []
    pauses = []
    word_lists = []
    for beat in sb.beats:
        res = await tts.synthesize(beat.narration, tmp_path / f"{beat.id}.wav")
        wavs.append(res.audio_path)
        pauses.append(beat.pause_after_s)
        word_lists.append(res.words)

    vo_wav = tmp_path / "voiceover.wav"
    spans, total_s = compositor.concat_beat_audios(wavs, pauses, vo_wav)
    assert total_s > 2.0
    for beat, (s, e), ws in zip(sb.beats, spans, word_lists):
        beat.start_s = s
        beat.end_s = e
        beat.words = [w.model_copy(update={"start_s": round(s + w.start_s, 3), "end_s": round(s + w.end_s, 3)}) for w in ws]
    sb.total_duration_s = total_s

    ass_path = subtitles.generate_ass_subtitles(sb, tmp_path / "captions.ass", style_name="viral_yellow")
    srt_path = subtitles.generate_srt_subtitles(sb, tmp_path / "captions.srt")
    ass_text = ass_path.read_text(encoding="utf-8")
    assert "PlayResX: 1080" in ass_text
    assert "PlayResY: 1920" in ass_text
    assert "380" in ass_text  # vertical safe-zone MarginV
    assert "Dialogue:" in ass_text
    assert "-->" in srt_path.read_text(encoding="utf-8")

    sfx_dir = tmp_path / "sfx"
    sfx_synth.generate_starter_sfx_files(sfx_dir, overwrite=True)

    raw_mp4 = tmp_path / "raw_video.mp4"
    compositor.build_simulated_video(sb, raw_mp4, sfx_dir=sfx_dir)
    raw_info = compositor.probe_media(raw_mp4)
    assert raw_info["has_video"] and raw_info["has_audio"]

    final_mp4 = tmp_path / "final_1080x1920.mp4"
    final_info = compositor.compose_final_video(raw_mp4, vo_wav, ass_path, final_mp4, sfx_volume=0.45)
    assert final_info["width"] == 1080
    assert final_info["height"] == 1920
    assert final_info["video_codec"] == "h264"
    assert final_info["has_audio"] is True
    assert final_info["duration_s"] >= total_s - 0.5
