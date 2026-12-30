"""ElevenLabs premium TTS provider using `/with-timestamps` for exact word timings."""

from __future__ import annotations

import base64
import os
from pathlib import Path

import httpx

from common.models import WordTiming
from media_mcp.tts.base import (
    TTSProvider,
    TTSResult,
    convert_to_wav_48k_stereo,
    proportional_word_timings,
)


def _chars_to_words(alignment: dict) -> list[WordTiming]:
    chars = alignment.get("characters", []) or []
    starts = alignment.get("character_start_times_seconds", []) or []
    ends = alignment.get("character_end_times_seconds", []) or []
    words: list[WordTiming] = []
    buf: list[str] = []
    w_start: float | None = None
    w_end = 0.0

    for ch, s, e in zip(chars, starts, ends):
        if str(ch).isspace():
            if buf and w_start is not None:
                words.append(WordTiming(text="".join(buf), start_s=round(w_start, 3), end_s=round(max(w_start + 0.03, w_end), 3)))
                buf = []
                w_start = None
        else:
            if w_start is None:
                w_start = float(s)
            buf.append(str(ch))
            w_end = float(e)

    if buf and w_start is not None:
        words.append(WordTiming(text="".join(buf), start_s=round(w_start, 3), end_s=round(max(w_start + 0.03, w_end), 3)))
    return words


class ElevenLabsTTSProvider(TTSProvider):
    """Calls ElevenLabs TTS with character timestamps (requires `ELEVENLABS_API_KEY`)."""

    name = "elevenlabs"
    DEFAULT_VOICE_ID = "pNInz6obpgDQGcFmaJgB"

    async def synthesize(
        self,
        text: str,
        out_wav_path: Path,
        voice: str = "",
        rate: str = "+0%",
        pitch: str = "+0Hz",
    ) -> TTSResult:
        api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("ELEVENLABS_API_KEY is not set. Set it in .env or use provider='edge'.")

        voice_id = voice or os.environ.get("ELEVENLABS_VOICE_ID", "").strip() or self.DEFAULT_VOICE_ID
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                url,
                headers={"xi-api-key": api_key, "Content-Type": "application/json"},
                json={
                    "text": text,
                    "model_id": os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2"),
                },
            )
            resp.raise_for_status()
            data = resp.json()

        audio_b64 = data.get("audio_base64", "")
        tmp_mp3 = out_wav_path.with_suffix(".el.mp3")
        tmp_mp3.parent.mkdir(parents=True, exist_ok=True)
        tmp_mp3.write_bytes(base64.b64decode(audio_b64))

        duration_s = convert_to_wav_48k_stereo(tmp_mp3, out_wav_path)
        tmp_mp3.unlink(missing_ok=True)

        alignment = data.get("alignment") or data.get("normalized_alignment") or {}
        words = _chars_to_words(alignment) or proportional_word_timings(text, duration_s)
        return TTSResult(audio_path=out_wav_path, duration_s=round(duration_s, 3), words=words)
