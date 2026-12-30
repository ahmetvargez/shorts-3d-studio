"""OpenAI Audio Speech TTS provider with optional faster-whisper word alignment."""

from __future__ import annotations

import os
from pathlib import Path

from common.models import WordTiming
from media_mcp.tts.base import (
    TTSProvider,
    TTSResult,
    convert_to_wav_48k_stereo,
    proportional_word_timings,
)


def _try_whisper_align(wav_path: Path) -> list[WordTiming]:
    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]
    except ImportError:
        return []
    model = WhisperModel("tiny", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(wav_path), word_timestamps=True)
    words: list[WordTiming] = []
    for seg in segments:
        for w in seg.words or []:
            tok = str(w.word).strip()
            if tok:
                words.append(WordTiming(text=tok, start_s=round(float(w.start), 3), end_s=round(float(w.end), 3)))
    return words


class OpenAITTSProvider(TTSProvider):
    """Calls OpenAI Audio Speech API (`gpt-4o-mini-tts` / `tts-1`) with word alignment fallback."""

    name = "openai"
    DEFAULT_VOICE = "onyx"

    async def synthesize(
        self,
        text: str,
        out_wav_path: Path,
        voice: str = "",
        rate: str = "+0%",
        pitch: str = "+0Hz",
    ) -> TTSResult:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set. Set it in .env or use provider='edge'.")

        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=api_key)
        tmp_mp3 = out_wav_path.with_suffix(".oai.mp3")
        tmp_mp3.parent.mkdir(parents=True, exist_ok=True)
        resp = await client.audio.speech.create(
            model=os.environ.get("OPENAI_TTS_MODEL", "gpt-4o-mini-tts"),
            voice=voice or self.DEFAULT_VOICE,
            input=text,
        )
        tmp_mp3.write_bytes(resp.read())

        duration_s = convert_to_wav_48k_stereo(tmp_mp3, out_wav_path)
        tmp_mp3.unlink(missing_ok=True)

        words = _try_whisper_align(out_wav_path) or proportional_word_timings(text, duration_s)
        return TTSResult(audio_path=out_wav_path, duration_s=round(duration_s, 3), words=words)
