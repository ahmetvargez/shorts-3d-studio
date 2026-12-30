"""FastMCP stdio server for TTS voiceover, word-highlighted ASS subtitles, and FFmpeg compositing."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from common.models import Storyboard
from common.paths import library_dir, output_dir
from media_mcp import compositor, subtitles
from media_mcp.tts.factory import get_tts_provider

mcp = MCPServer("shorts-media")


@mcp.tool()
async def synthesize_storyboard_audio(
    storyboard_path: str,
    provider: str = "",
    voice: str = "",
    rate: str = "",
    pause_ms: int = -1,
    out_dir: str = "",
) -> dict[str, Any]:
    """Synthesize voiceover per beat, stamp exact timestamps into storyboard.timed.json, and emit voiceover.wav."""
    sb_file = Path(storyboard_path).expanduser().resolve()
    sb = Storyboard.model_validate_json(sb_file.read_text(encoding="utf-8"))

    chosen_provider = (provider or sb.voice.provider or "edge").strip()
    chosen_voice = voice or sb.voice.voice
    chosen_rate = rate or sb.voice.rate
    tts = get_tts_provider(chosen_provider)

    work_dir = Path(out_dir).expanduser().resolve() if out_dir else output_dir() / sb.project_id
    beats_dir = work_dir / "beats"
    beats_dir.mkdir(parents=True, exist_ok=True)

    beat_wavs: list[Path] = []
    pauses_s: list[float] = []
    beat_word_lists = []

    for idx, beat in enumerate(sb.beats):
        beat_wav = beats_dir / f"beat_{idx:02d}_{beat.id}.wav"
        res = await tts.synthesize(
            text=beat.narration,
            out_wav_path=beat_wav,
            voice=chosen_voice,
            rate=chosen_rate,
            pitch=sb.voice.pitch,
        )
        beat_wavs.append(res.audio_path)
        pauses_s.append((pause_ms / 1000.0) if pause_ms >= 0 else beat.pause_after_s)
        beat_word_lists.append(res.words)

    voiceover_wav = work_dir / "voiceover.wav"
    spans, total_s = compositor.concat_beat_audios(beat_wavs, pauses_s, voiceover_wav)

    for beat, (start_s, end_s), local_words in zip(sb.beats, spans, beat_word_lists):
        beat.start_s = start_s
        beat.end_s = end_s
        beat.words = [
            w.model_copy(
                update={
                    "start_s": round(start_s + w.start_s, 3),
                    "end_s": round(start_s + w.end_s, 3),
                }
            )
            for w in local_words
        ]

    sb.voice.provider = chosen_provider
    if chosen_voice:
        sb.voice.voice = chosen_voice
    sb.total_duration_s = total_s

    timed_path = work_dir / "storyboard.timed.json"
    timed_path.write_text(sb.model_dump_json(indent=2), encoding="utf-8")

    return {
        "project_id": sb.project_id,
        "provider": chosen_provider,
        "total_duration_s": total_s,
        "voiceover_wav": str(voiceover_wav),
        "timed_storyboard_path": str(timed_path),
        "beats": [{"id": b.id, "start_s": b.start_s, "end_s": b.end_s, "words": len(b.words)} for b in sb.beats],
    }


@mcp.tool()
def generate_subtitles(timed_storyboard_path: str, style: str = "") -> dict[str, str]:
    """Generate TikTok/Reels/Shorts word-highlighted .ass and backup .srt subtitles."""
    sb_file = Path(timed_storyboard_path).expanduser().resolve()
    sb = Storyboard.model_validate_json(sb_file.read_text(encoding="utf-8"))
    chosen_style = style or sb.voice.subtitle_style or "viral_yellow"

    ass_path = sb_file.parent / "captions.ass"
    srt_path = sb_file.parent / "captions.srt"
    subtitles.generate_ass_subtitles(sb, ass_path, style_name=chosen_style)
    subtitles.generate_srt_subtitles(sb, srt_path)
    return {"ass_path": str(ass_path), "srt_path": str(srt_path), "style": chosen_style}


@mcp.tool()
def render_simulated_video(timed_storyboard_path: str, out_mp4: str = "", include_sfx: bool = True) -> dict[str, Any]:
    """Render a 1080x1920 preview plate with beat titles and SFX bed (testing without Unity)."""
    sb_file = Path(timed_storyboard_path).expanduser().resolve()
    sb = Storyboard.model_validate_json(sb_file.read_text(encoding="utf-8"))
    target = Path(out_mp4).expanduser().resolve() if out_mp4 else sb_file.parent / "raw_video.mp4"
    sfx_dir = library_dir() / "sfx" if include_sfx else None
    compositor.build_simulated_video(sb, target, sfx_dir=sfx_dir)
    return compositor.probe_media(target)


@mcp.tool()
def compose_final_video(
    raw_video_path: str,
    voiceover_path: str,
    subtitles_ass_path: str,
    output_path: str,
    bgm_path: str = "",
    sfx_volume: float = 0.42,
    bgm_volume: float = 0.10,
    voice_volume: float = 1.0,
) -> dict[str, Any]:
    """Mux raw 3D video (preserving Unity SFX audio), voiceover, optional BGM, and burned-in ASS subtitles."""
    bgm = Path(bgm_path).expanduser().resolve() if bgm_path else None
    return compositor.compose_final_video(
        raw_video_path=Path(raw_video_path).expanduser().resolve(),
        voiceover_path=Path(voiceover_path).expanduser().resolve(),
        subtitles_ass_path=Path(subtitles_ass_path).expanduser().resolve(),
        output_path=Path(output_path).expanduser().resolve(),
        bgm_path=bgm,
        sfx_volume=sfx_volume,
        bgm_volume=bgm_volume,
        voice_volume=voice_volume,
    )


@mcp.tool()
def probe_media(path: str) -> dict[str, Any]:
    """Inspect duration, resolution, codecs, and audio/video streams with ffprobe."""
    return compositor.probe_media(Path(path).expanduser().resolve())


def main() -> None:
    """CLI entry point for `shorts-media-mcp`."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
