"""Optional offline Kokoro ONNX TTS provider."""

from __future__ import annotations

import os
from pathlib import Path

from media_mcp.tts.base import (
    TTSProvider,
    TTSResult,
    convert_to_wav_48k_stereo,
    proportional_word_timings,
)


class KokoroTTSProvider(TTSProvider):
    """Offline local TTS using `kokoro-onnx` (install extra: `uv sync --extra kokoro`)."""

    name = "kokoro"
    DEFAULT_VOICE = "am_michael"

    async def synthesize(
        self,
        text: str,
        out_wav_path: Path,
        voice: str = "",
        rate: str = "+0%",
        pitch: str = "+0Hz",
    ) -> TTSResult:
        try:
            import soundfile as sf  # type: ignore[import-not-found]
            from kokoro_onnx import Kokoro  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Kokoro TTS requires optional dependencies. Run `uv sync --extra kokoro` "
                "and set KOKORO_MODEL_PATH & KOKORO_VOICES_PATH."
            ) from exc

        model_path = os.environ.get("KOKORO_MODEL_PATH", "kokoro-v1.0.onnx")
        voices_path = os.environ.get("KOKORO_VOICES_PATH", "voices-v1.0.bin")
        kokoro = Kokoro(model_path, voices_path)
        samples, sample_rate = kokoro.create(text, voice=voice or self.DEFAULT_VOICE, speed=1.05, lang="en-us")

        tmp_wav = out_wav_path.with_suffix(".kokoro.wav")
        tmp_wav.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(tmp_wav), samples, sample_rate)

        duration_s = convert_to_wav_48k_stereo(tmp_wav, out_wav_path)
        tmp_wav.unlink(missing_ok=True)
        words = proportional_word_timings(text, duration_s)
        return TTSResult(audio_path=out_wav_path, duration_s=round(duration_s, 3), words=words)
