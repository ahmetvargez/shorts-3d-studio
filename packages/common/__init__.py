"""Shared data models and path utilities for Shorts 3D Studio."""

from common.models import (
    AssetCatalog,
    AssetCatalogEntry,
    AssetKind,
    Beat,
    BeatAction,
    BeatActionType,
    CameraMode,
    CameraSpec,
    CameraTransition,
    EnvironmentSpec,
    Storyboard,
    VfxType,
    VoiceSpec,
    WordTiming,
)
from common.paths import (
    library_dir,
    output_dir,
    repo_root,
    unity_project_dir,
    unity_shared_library_dir,
)

__all__ = [
    "AssetCatalog",
    "AssetCatalogEntry",
    "AssetKind",
    "Beat",
    "BeatAction",
    "BeatActionType",
    "CameraMode",
    "CameraSpec",
    "CameraTransition",
    "EnvironmentSpec",
    "Storyboard",
    "VfxType",
    "VoiceSpec",
    "WordTiming",
    "library_dir",
    "output_dir",
    "repo_root",
    "unity_project_dir",
    "unity_shared_library_dir",
]
