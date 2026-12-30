"""Deterministic offline mock TTS provider for tests and network-isolated smoke runs."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from common.models import WordTiming
from media_mcp.tts.base import TTSProvider, TTSResult

SAMPLE_RATE = 48_000


class MockTTSProvider(TTSProvider):
    """Synthesizes gentle cadence-modulated tone pulses matching each spoken word."""

    name = "mock"

    async def synthesize(
        self,
        text: str,
        out_wav_path: Path,
        voice: str = "",
        rate: str = "+0%",
        pitch: str = "+0Hz",
    ) -> TTSResult:
        tokens = [w for w in text.strip().split() if w]
        if not tokens:
            tokens = ["..."]

        chunks: list[np.ndarray] = []
        words: list[WordTiming] = []
        cursor = 0.04
        chunks.append(np.zeros(int(SAMPLE_RATE * cursor), dtype=np.float64))

        for i, tok in enumerate(tokens):
            dur_s = round(max(0.16, min(0.55, 0.11 + 0.036 * len(tok))), 3)
            n = int(SAMPLE_RATE * dur_s)
            t = np.linspace(0.0, dur_s, n, endpoint=False)
            base_f = 155.0 + (i % 5) * 14.0
            env = np.sin(np.pi * np.linspace(0.0, 1.0, n)) ** 0.45
            tone = 0.22 * np.sin(2.0 * np.pi * base_f * t) + 0.08 * np.sin(4.0 * np.pi * base_f * t)
            chunks.append(tone * env)

            gap_s = 0.035
            chunks.append(np.zeros(int(SAMPLE_RATE * gap_s), dtype=np.float64))
            words.append(WordTiming(text=tok, start_s=round(cursor, 3), end_s=round(cursor + dur_s, 3)))
            cursor += dur_s + gap_s

        mono = np.concatenate(chunks)
        stereo = np.column_stack([mono, mono])
        pcm = np.clip(stereo * 32767.0, -32768, 32767).astype("<i2")

        out_wav_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out_wav_path), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(pcm.tobytes())

        total_s = round(len(mono) / float(SAMPLE_RATE), 3)
        return TTSResult(audio_path=out_wav_path, duration_s=total_s, words=words)
