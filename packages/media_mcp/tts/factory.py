"""Factory for pluggable TTS providers."""

from __future__ import annotations

from media_mcp.tts.base import TTSProvider
from media_mcp.tts.edge_provider import EdgeTTSProvider
from media_mcp.tts.elevenlabs_provider import ElevenLabsTTSProvider
from media_mcp.tts.kokoro_provider import KokoroTTSProvider
from media_mcp.tts.mock_provider import MockTTSProvider
from media_mcp.tts.openai_provider import OpenAITTSProvider

_PROVIDERS: dict[str, type[TTSProvider]] = {
    "edge": EdgeTTSProvider,
    "elevenlabs": ElevenLabsTTSProvider,
    "openai": OpenAITTSProvider,
    "kokoro": KokoroTTSProvider,
    "mock": MockTTSProvider,
}


def get_tts_provider(name: str = "edge") -> TTSProvider:
    key = name.strip().lower()
    if key not in _PROVIDERS:
        raise ValueError(f"Unknown TTS provider '{name}'. Supported: {sorted(_PROVIDERS)}")
    return _PROVIDERS[key]()
