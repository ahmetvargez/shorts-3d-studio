"""Free Microsoft Edge Neural TTS provider with native WordBoundary timestamps."""

from __future__ import annotations

from pathlib import Path

from common.models import WordTiming
from media_mcp.tts.base import (
    TTSProvider,
    TTSResult,
    convert_to_wav_48k_stereo,
    proportional_word_timings,
)


class EdgeTTSProvider(TTSProvider):
    """Uses `edge-tts` (no API key required, 100+ languages including English & Turkish)."""

    name = "edge"
    DEFAULT_VOICE = "en-US-ChristopherNeural"

    async def synthesize(
        self,
        text: str,
        out_wav_path: Path,
        voice: str = "",
        rate: str = "+5%",
        pitch: str = "+0Hz",
    ) -> TTSResult:
        import edge_tts

        chosen_voice = voice or self.DEFAULT_VOICE
        tmp_mp3 = out_wav_path.with_suffix(".edge.mp3")
        tmp_mp3.parent.mkdir(parents=True, exist_ok=True)

        comm = edge_tts.Communicate(
            text=text,
            voice=chosen_voice,
            rate=rate or "+0%",
            pitch=pitch or "+0Hz",
            boundary="WordBoundary",
        )
        words: list[WordTiming] = []
        with tmp_mp3.open("wb") as f:
            async for chunk in comm.stream():
                ctype = chunk.get("type")
                if ctype == "audio":
                    f.write(chunk["data"])
                elif ctype == "WordBoundary":
                    start_s = float(chunk["offset"]) / 10_000_000.0
                    dur_s = float(chunk["duration"]) / 10_000_000.0
                    word_text = str(chunk.get("text", "")).strip()
                    if word_text:
                        words.append(
                            WordTiming(
                                text=word_text,
                                start_s=round(start_s, 3),
                                end_s=round(start_s + max(0.03, dur_s), 3),
                            )
                        )

        duration_s = convert_to_wav_48k_stereo(tmp_mp3, out_wav_path)
        tmp_mp3.unlink(missing_ok=True)

        if not words:
            words = proportional_word_timings(text, duration_s)

        return TTSResult(audio_path=out_wav_path, duration_s=round(duration_s, 3), words=words)
