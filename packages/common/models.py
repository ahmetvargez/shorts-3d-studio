"""Canonical Pydantic v2 models shared across Python MCPs, CLI, and Unity C#."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

CameraMode = Literal["preset", "custom"]
CameraTransition = Literal["cut", "smooth", "orbit"]
AssetKind = Literal["model", "material", "hdri", "prefab", "sfx"]
VfxType = Literal["toxic_gas", "rain", "airflow", "sparks", "warning_glow"]
BeatActionType = Literal[
    "spawn_asset",
    "pop_in",
    "move_to",
    "rotate_to",
    "spin",
    "hide",
    "set_material",
    "set_vfx",
    "set_water_level",
    "set_cutaway",
    "highlight",
    "play_sfx",
    "stop_sfx",
]


class WordTiming(BaseModel):
    """Exact millisecond-level word timestamp emitted by TTS/alignment."""

    text: str
    start_s: float = Field(ge=0.0)
    end_s: float = Field(ge=0.0)


class CameraSpec(BaseModel):
    """Vertical 9:16 camera choreography specification for a single beat."""

    mode: CameraMode = "preset"
    preset: str = "isometric_overview"
    position: list[float] | None = Field(default=None, min_length=3, max_length=3)
    look_at: list[float] | None = Field(default=None, min_length=3, max_length=3)
    fov: float = Field(default=45.0, ge=15.0, le=90.0)
    transition: CameraTransition = "smooth"
    transition_s: float = Field(default=0.6, ge=0.0, le=5.0)
    orbit_speed_deg: float = Field(default=0.0, ge=-180.0, le=180.0)
    shake_intensity: float = Field(default=0.0, ge=0.0, le=2.0)
    shake_duration_s: float = Field(default=0.0, ge=0.0, le=10.0)


class BeatAction(BaseModel):
    """Declarative action interpreted by Unity's ShortsDirector."""

    type: BeatActionType
    target: str = ""
    asset_id: str | None = None
    primitive_shape: str | None = None
    position: list[float] | None = Field(default=None, min_length=3, max_length=3)
    rotation: list[float] | None = Field(default=None, min_length=3, max_length=3)
    scale: list[float] | None = Field(default=None, min_length=3, max_length=3)
    material_id: str | None = None
    color_hex: str | None = None
    vfx_type: VfxType | None = None
    enabled: bool = True
    intensity: float = Field(default=1.0, ge=0.0, le=10.0)
    water_level: float | None = None
    cutaway_plane: list[float] | None = Field(default=None, min_length=4, max_length=4)
    spin_axis: list[float] | None = Field(default=None, min_length=3, max_length=3)
    spin_dps: float = 0.0
    sfx_id: str | None = None
    sfx_loop: bool = False
    sfx_volume: float = Field(default=0.7, ge=0.0, le=1.0)
    delay_s: float = Field(default=0.0, ge=0.0)
    duration_s: float = Field(default=0.45, ge=0.0)


class Beat(BaseModel):
    """One narrative & visual beat locked to its synthesized voiceover window."""

    id: str
    title: str = ""
    narration: str
    pause_after_s: float = Field(default=0.22, ge=0.0, le=3.0)
    start_s: float = Field(default=0.0, ge=0.0)
    end_s: float = Field(default=0.0, ge=0.0)
    words: list[WordTiming] = Field(default_factory=list)
    camera: CameraSpec = Field(default_factory=CameraSpec)
    actions: list[BeatAction] = Field(default_factory=list)
    sfx_cue: str | None = None
    sfx_loop: str | None = None
    sfx_volume: float = Field(default=0.7, ge=0.0, le=1.0)


class EnvironmentSpec(BaseModel):
    """Global lighting, skybox HDRI, and ground plane settings."""

    hdri_id: str | None = None
    lighting_mood: str = "daylight"
    ground_material_id: str | None = None
    ambient_color_hex: str = "#D7E3F0"
    sky_color_hex: str = "#6B92B8"


class VoiceSpec(BaseModel):
    """Pluggable TTS settings stored directly with the storyboard."""

    provider: str = "edge"
    voice: str = "en-US-ChristopherNeural"
    rate: str = "+5%"
    pitch: str = "+0Hz"
    subtitle_style: str = "viral_yellow"


class Storyboard(BaseModel):
    """Top-level contract written by the AI director and consumed by Media + Unity."""

    schema_version: str = "1.0"
    project_id: str
    title: str
    fps: int = Field(default=30, ge=12, le=120)
    width: int = Field(default=1080, ge=240, le=4320)
    height: int = Field(default=1920, ge=240, le=4320)
    voice: VoiceSpec = Field(default_factory=VoiceSpec)
    environment: EnvironmentSpec = Field(default_factory=EnvironmentSpec)
    assets_required: list[str] = Field(default_factory=list)
    sfx_required: list[str] = Field(default_factory=list)
    beats: list[Beat] = Field(default_factory=list)
    total_duration_s: float = Field(default=0.0, ge=0.0)


class AssetCatalogEntry(BaseModel):
    """Entry inside `library/catalog.json` for reusable models, materials, HDRIs, and SFX."""

    id: str
    name: str
    kind: AssetKind
    source: str
    license: str = "CC0"
    tags: list[str] = Field(default_factory=list)
    local_path: str
    unity_asset_path: str = ""
    bounds_meters: list[float] | None = Field(default=None, min_length=3, max_length=3)
    pivot: str = "bottom_center"
    duration_s: float | None = None
    loopable: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class AssetCatalog(BaseModel):
    """Root manifest of all shared CC0 assets available across video projects."""

    version: str = "1.0"
    assets: list[AssetCatalogEntry] = Field(default_factory=list)
