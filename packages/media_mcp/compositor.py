"""FFmpeg media probing, voiceover concatenation, simulated preview renderer, and final compositor."""

from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np

from common.models import Storyboard


def _escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape filesystem path safely for FFmpeg `ass=` / `subtitles=` filtergraph."""
    s = str(path.resolve()).replace("\\", "/")
    s = s.replace(":", "\\:").replace("'", "\\'")
    return s


def _find_font_file() -> str:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return ""


def probe_media(path: Path) -> dict[str, Any]:
    """Return structured `ffprobe` metadata for any audio or video file."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(proc.stdout)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = info.get("format", {})
    return {
        "path": str(path),
        "duration_s": round(float(fmt.get("duration", 0.0)), 3),
        "size_bytes": int(fmt.get("size", 0)),
        "has_video": video is not None,
        "has_audio": audio is not None,
        "width": int(video["width"]) if video and "width" in video else None,
        "height": int(video["height"]) if video and "height" in video else None,
        "video_codec": video.get("codec_name") if video else None,
        "audio_codec": audio.get("codec_name") if audio else None,
        "sample_rate": int(audio["sample_rate"]) if audio and "sample_rate" in audio else None,
    }


def concat_beat_audios(
    beat_wavs: list[Path],
    pauses_s: list[float],
    out_wav: Path,
) -> tuple[list[tuple[float, float]], float]:
    """Concatenate normalized 48kHz stereo WAV beats with silence pauses; return global beat spans."""
    if not beat_wavs:
        raise ValueError("No beat audio files provided.")

    sample_rate = 48_000
    channels = 2
    spans: list[tuple[float, float]] = []
    chunks: list[np.ndarray] = []
    cursor_frames = 0

    for idx, wav_path in enumerate(beat_wavs):
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getframerate() == sample_rate, f"Expected {sample_rate}Hz WAV: {wav_path}"
            assert wf.getnchannels() == channels, f"Expected stereo WAV: {wav_path}"
            raw = wf.readframes(wf.getnframes())
            pcm = np.frombuffer(raw, dtype="<i2").reshape(-1, channels)

        start_s = cursor_frames / float(sample_rate)
        chunks.append(pcm)
        cursor_frames += len(pcm)
        end_s = cursor_frames / float(sample_rate)
        spans.append((round(start_s, 3), round(end_s, 3)))

        pause_s = pauses_s[idx] if idx < len(pauses_s) else 0.0
        if pause_s > 0.0 and idx < len(beat_wavs) - 1:
            pause_frames = int(round(pause_s * sample_rate))
            chunks.append(np.zeros((pause_frames, channels), dtype="<i2"))
            cursor_frames += pause_frames

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    merged = np.concatenate(chunks, axis=0)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(merged.tobytes())

    total_s = round(cursor_frames / float(sample_rate), 3)
    return spans, total_s


def _load_wav_mono_float(path: Path, target_sr: int = 48_000) -> np.ndarray:
    """Load any WAV as mono float64 resampled linearly to `target_sr`."""
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sw == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    else:
        raise ValueError(f"Unsupported sample width {sw} in {path}")
    if nch > 1:
        data = data.reshape(-1, nch).mean(axis=1)
    if sr != target_sr and len(data) > 1:
        new_len = int(round(len(data) * (target_sr / float(sr))))
        x_old = np.linspace(0.0, 1.0, len(data))
        x_new = np.linspace(0.0, 1.0, new_len)
        data = np.interp(x_new, x_old, data)
    return data


def _build_sfx_bed(storyboard: Storyboard, sfx_dir: Path, out_wav: Path, sr: int = 48_000) -> Path:
    """Mix beat `sfx_cue` and `sfx_loop` cues into a stereo WAV mirroring Unity Recorder's audio track."""
    total_frames = max(1, int(round(storyboard.total_duration_s * sr)))
    bed = np.zeros(total_frames, dtype=np.float64)

    for beat in storyboard.beats:
        b_start = int(round(beat.start_s * sr))
        b_end = min(total_frames, int(round(beat.end_s * sr)))
        vol = float(beat.sfx_volume)

        if beat.sfx_cue:
            cue_file = sfx_dir / f"{beat.sfx_cue}.wav"
            if cue_file.exists():
                samples = _load_wav_mono_float(cue_file, sr) * vol
                end_idx = min(total_frames, b_start + len(samples))
                bed[b_start:end_idx] += samples[: end_idx - b_start]

        if beat.sfx_loop:
            loop_file = sfx_dir / f"{beat.sfx_loop}.wav"
            if loop_file.exists() and b_end > b_start:
                unit = _load_wav_mono_float(loop_file, sr)
                span_len = b_end - b_start
                reps = int(np.ceil(span_len / float(max(1, len(unit)))))
                looped = np.tile(unit, reps)[:span_len] * (vol * 0.55)
                # Gentle 0.12s fade-in/out
                fade_n = min(int(0.12 * sr), span_len // 4)
                if fade_n > 1:
                    ramp = np.linspace(0.0, 1.0, fade_n)
                    looped[:fade_n] *= ramp
                    looped[-fade_n:] *= ramp[::-1]
                bed[b_start:b_end] += looped

    # Normalize gently if clipping
    peak = float(np.max(np.abs(bed))) if bed.size else 0.0
    if peak > 0.92:
        bed = bed / peak * 0.92
    stereo = np.column_stack([bed, bed])
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype("<i2")

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_wav


def build_simulated_video(
    storyboard: Storyboard,
    out_mp4: Path,
    sfx_dir: Path | None = None,
) -> Path:
    """Create a 1080x1920 30fps beat-annotated preview video with SFX bed (mirrors Unity raw_video.mp4)."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    palette = ["#1d2b3a", "#2b1d24", "#1b3038", "#182436", "#1d3328", "#222f3e"]
    font_path = _find_font_file()
    font_arg = f":fontfile='{_escape_ffmpeg_filter_path(Path(font_path))}'" if font_path else ""

    seg_paths: list[Path] = []
    tmp_dir = out_mp4.parent / "_sim_segs"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    for idx, beat in enumerate(storyboard.beats):
        next_start = storyboard.beats[idx + 1].start_s if idx + 1 < len(storyboard.beats) else storyboard.total_duration_s
        dur = max(0.25, round(next_start - beat.start_s, 3))
        color = palette[idx % len(palette)]
        seg_mp4 = tmp_dir / f"seg_{idx:02d}.mp4"
        def _esc(val: str) -> str:
            return val.replace("\\", "\\\\").replace(":", "\\:").replace("'", "").replace("%", "\\%")

        safe_title = _esc(beat.title or beat.id)
        safe_meta = _esc(f"BEAT {idx + 1}/{len(storyboard.beats)}  |  CAM: {beat.camera.preset}")
        safe_sfx = _esc(f"SFX: {beat.sfx_cue or 'none'} / LOOP: {beat.sfx_loop or 'none'}")
        vf = (
            f"drawbox=x=90:y=260:w={storyboard.width - 180}:h=760:color=white@0.09:t=fill,"
            f"drawbox=x=90:y=260:w={storyboard.width - 180}:h=760:color=white@0.25:t=4,"
            f"drawtext=text='SHORTS 3D STUDIO - PREVIEW'{font_arg}:fontsize=30:fontcolor=0x88CCFF:x=(w-text_w)/2:y=150,"
            f"drawtext=text='{safe_meta}'{font_arg}:fontsize=34:fontcolor=white@0.85:x=(w-text_w)/2:y=340,"
            f"drawtext=text='{safe_title}'{font_arg}:fontsize=56:fontcolor=0xFFEA00:x=(w-text_w)/2:y=560,"
            f"drawtext=text='{safe_sfx}'{font_arg}:fontsize=28:fontcolor=white@0.70:x=(w-text_w)/2:y=680"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s={storyboard.width}x{storyboard.height}:r={storyboard.fps}:d={dur}",
                "-vf",
                vf,
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "ultrafast",
                str(seg_mp4),
            ],
            capture_output=True,
            check=True,
        )
        seg_paths.append(seg_mp4)

    concat_list = tmp_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in seg_paths) + "\n", encoding="utf-8")

    silent_mp4 = tmp_dir / "silent.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(silent_mp4),
        ],
        capture_output=True,
        check=True,
    )

    if sfx_dir is not None and sfx_dir.exists():
        sfx_wav = _build_sfx_bed(storyboard, sfx_dir, tmp_dir / "sfx_bed.wav")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(silent_mp4),
                "-i",
                str(sfx_wav),
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                str(out_mp4),
            ],
            capture_output=True,
            check=True,
        )
    else:
        silent_mp4.replace(out_mp4)

    return out_mp4


def compose_final_video(
    raw_video_path: Path,
    voiceover_path: Path,
    subtitles_ass_path: Path,
    output_path: Path,
    bgm_path: Path | None = None,
    sfx_volume: float = 0.42,
    bgm_volume: float = 0.10,
    voice_volume: float = 1.0,
) -> dict[str, Any]:
    """Combine Unity raw video (with optional SFX audio track) + voiceover + optional BGM + ASS captions."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    raw_info = probe_media(raw_video_path)
    has_raw_sfx = bool(raw_info["has_audio"])

    inputs: list[str] = ["-i", str(raw_video_path), "-i", str(voiceover_path)]
    filter_parts: list[str] = []
    mix_labels: list[str] = []

    # Voice track
    filter_parts.append(f"[1:a]volume={voice_volume:.3f},aresample=48000[voice]")
    mix_labels.append("[voice]")

    # Embedded Unity SFX track from raw_video_path
    if has_raw_sfx and sfx_volume > 0.0:
        filter_parts.append(f"[0:a]volume={sfx_volume:.3f},aresample=48000[sfx]")
        mix_labels.append("[sfx]")

    # Optional looped background music bed
    if bgm_path is not None and bgm_path.exists() and bgm_volume > 0.0:
        inputs.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        filter_parts.append(f"[2:a]volume={bgm_volume:.3f},aresample=48000[bgm]")
        mix_labels.append("[bgm]")

    n_mix = len(mix_labels)
    if n_mix == 1:
        filter_parts.append("[voice]anull[aout]")
    else:
        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={n_mix}:duration=first:dropout_transition=0:normalize=0[aout]"
        )

    ass_escaped = _escape_ffmpeg_filter_path(subtitles_ass_path)
    vf = f"ass='{ass_escaped}'"
    filter_parts.append(f"[0:v]{vf}[vout]")

    cmd = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        "[vout]",
        "-map",
        "[aout]",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        "-shortest",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return probe_media(output_path)
