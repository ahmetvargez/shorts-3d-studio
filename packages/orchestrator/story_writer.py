"""OpenRouter-powered Storyboard writer producing schema-validated 3D vertical explainer stories."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from openai import OpenAI

from common.models import Storyboard

SYSTEM_PROMPT = """You are an elite short-form 3D science & DIY video director for TikTok, Instagram Reels, and YouTube Shorts.
Write a punchy, high-retention 5-to-7 beat cause-and-effect story (like: build bunker -> air gets toxic -> add exhaust fan -> rain floods in -> add rain hood & drain -> dry livable bunker).

Return ONLY valid JSON matching the Storyboard schema with:
- A catchy scroll-stopping hook in beat 1.
- Escalating problem/solution beats (~10-16 words per beat).
- Clear 3D cutaway staging centered near (0, 0, 0) using primitive_shape fallbacks + asset_id names.
- Built-in VFX where helpful: "toxic_gas", "rain", "airflow", "sparks", "warning_glow".
- Built-in SFX cues from: "pop", "whoosh", "thud_concrete", "alarm_toxic", "toxic_hiss_loop", "fan_hum_loop", "rain_storm_loop", "water_drain_loop", "spark_zap", "success_chime".
- Camera presets from: "isometric_overview", "interior_closeup", "vent_closeup", "storm_wide", "drain_low", "hero_orbit".
Do NOT wrap JSON in markdown prose."""


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug[:40] or "short_video"


def _extract_json(raw: str) -> dict:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def write_storyboard_with_openrouter(
    idea: str,
    model: str | None = None,
    voice_provider: str = "edge",
    voice: str = "en-US-ChristopherNeural",
    output_path: Path | None = None,
) -> Storyboard:
    """Generate and validate a Storyboard JSON from a plain-text video idea via OpenRouter."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. Add it to .env or pass an existing storyboard with `shorts-studio run-storyboard`."
        )

    chosen_model = model or os.environ.get("OPENROUTER_MODEL", "anthropic/claude-sonnet-4")
    client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=api_key)

    schema_json = json.dumps(Storyboard.model_json_schema())
    prompt = (
        f"Idea: {idea}\n"
        f"Target project_id: {_slugify(idea)}\n"
        f"Voice settings: provider='{voice_provider}', voice='{voice}'\n\n"
        f"JSON Schema:\n{schema_json}"
    )

    last_err: Exception | None = None
    for attempt in range(2):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt if attempt == 0 else f"{prompt}\n\nPrevious error to fix: {last_err}"},
        ]
        resp = client.chat.completions.create(
            model=chosen_model,
            messages=messages,
            temperature=0.6,
        )
        content = resp.choices[0].message.content or ""
        try:
            data = _extract_json(content)
            sb = Storyboard.model_validate(data)
            if output_path is not None:
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(sb.model_dump_json(indent=2), encoding="utf-8")
            return sb
        except Exception as exc:
            last_err = exc

    raise RuntimeError(f"Failed to generate valid Storyboard after 2 attempts: {last_err}")
