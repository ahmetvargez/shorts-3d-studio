"""Abstract TTSProvider interface and proportional word-timing fallback helper."""

from __future__ import annotations

import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from common.models import WordTiming


@dataclass
class TTSResult:
    """Output produced by synthesizing a single narration beat."""

    audio_path: Path
    duration_s: float
    words: list[WordTiming]


def probe_audio_duration(path: Path) -> float:
    """Return exact audio duration in seconds using ffprobe."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return max(0.05, float(proc.stdout.strip()))


def convert_to_wav_48k_stereo(src: Path, dst: Path) -> float:
    """Normalize any audio file to 48 kHz stereo PCM WAV for clean concatenation."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(dst),
        ],
        capture_output=True,
        check=True,
    )
    return probe_audio_duration(dst)


def proportional_word_timings(text: str, duration_s: float) -> list[WordTiming]:
    """Fallback character-weighted word timings when a TTS backend omits word boundaries."""
    tokens = [w for w in text.strip().split() if w]
    if not tokens:
        return []
    weights = [max(1, len(tok)) for tok in tokens]
    total_w = float(sum(weights))
    usable_dur = max(0.1, duration_s - 0.04)
    cursor = 0.02
    words: list[WordTiming] = []
    for tok, w in zip(tokens, weights):
        seg = usable_dur * (w / total_w)
        end = min(duration_s, cursor + seg)
        words.append(WordTiming(text=tok, start_s=round(cursor, 3), end_s=round(max(cursor + 0.03, end), 3)))
        cursor = end
    return words


class TTSProvider(ABC):
    """Unified async interface for Edge-TTS, ElevenLabs, OpenAI, Kokoro, and Mock TTS."""

    name: str = "base"

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        out_wav_path: Path,
        voice: str = "",
        rate: str = "+0%",
        pitch: str = "+0Hz",
    ) -> TTSResult:
        """Synthesize `text` to 48 kHz stereo WAV at `out_wav_path` with word timings."""
