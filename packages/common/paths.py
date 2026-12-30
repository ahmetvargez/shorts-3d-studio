"""Filesystem path resolution helpers for Shorts 3D Studio."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    """Return the root directory of the shorts-3d-studio repository."""
    return Path(__file__).resolve().parents[2]


def library_dir() -> Path:
    """Return the shared asset/material/SFX library directory."""
    override = os.environ.get("SHORTS_LIBRARY_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return repo_root() / "library"


def output_dir() -> Path:
    """Return the directory where rendered outputs and timed storyboards are stored."""
    override = os.environ.get("SHORTS_OUTPUT_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return repo_root() / "output"


def unity_project_dir() -> Path | None:
    """Return the configured local Unity project path, or None if unset."""
    raw = os.environ.get("UNITY_PROJECT_PATH", "").strip()
    if not raw or raw == "/path/to/YourUnityShortsProject":
        return None
    return Path(raw).expanduser().resolve()


def unity_shared_library_dir() -> Path | None:
    """Return `<UNITY_PROJECT_PATH>/Assets/SharedLibrary` if Unity project path is set."""
    project = unity_project_dir()
    if project is None:
        return None
    return project / "Assets" / "SharedLibrary"
