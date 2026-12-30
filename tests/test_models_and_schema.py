"""Tests for shared Pydantic models, storyboard schema, demo file, and C# JSON parity."""

from __future__ import annotations

import json
import re
from pathlib import Path

from jsonschema import validate

from common.models import Beat, BeatAction, CameraSpec, EnvironmentSpec, Storyboard, VoiceSpec, WordTiming
from common.paths import repo_root


def test_bunker_demo_validates_against_model_and_schema() -> None:
    root = repo_root()
    demo_path = root / "examples" / "bunker_demo" / "storyboard.json"
    data = json.loads(demo_path.read_text(encoding="utf-8"))

    sb = Storyboard.model_validate(data)
    assert sb.project_id == "bunker_demo"
    assert sb.width == 1080 and sb.height == 1920
    assert len(sb.beats) == 6
    assert "thud_concrete" in sb.sfx_required
    assert "water_drain_loop" in sb.sfx_required

    schema = Storyboard.model_json_schema()
    schema_path = root / "schemas" / "storyboard.schema.json"
    if schema_path.exists():
        stored_schema = json.loads(schema_path.read_text(encoding="utf-8"))
        assert stored_schema["title"] == schema["title"]
    validate(instance=data, schema=schema)


def test_csharp_storyboard_models_json_property_parity() -> None:
    cs_path = repo_root() / "unity-package" / "Runtime" / "StoryboardModels.cs"
    cs_text = cs_path.read_text(encoding="utf-8")
    cs_props = set(re.findall(r'\[JsonProperty\("([^"]+)"\)\]', cs_text))

    py_fields: set[str] = set()
    for model_cls in (WordTiming, CameraSpec, BeatAction, Beat, EnvironmentSpec, VoiceSpec, Storyboard):
        py_fields.update(model_cls.model_fields.keys())

    missing = py_fields - cs_props
    assert not missing, f"Unity StoryboardModels.cs missing JsonProperty fields: {sorted(missing)}"
