"""Pack PBR texture maps into Unity URP Lit Metallic/Smoothness MaskMap + manifest JSON."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image


def _load_gray(path: Path, size: tuple[int, int] | None = None) -> np.ndarray:
    img = Image.open(path).convert("L")
    if size is not None and img.size != size:
        img = img.resize(size, Image.Resampling.BILINEAR)
    return np.asarray(img, dtype=np.uint8)


def _find_map(folder: Path, keywords: tuple[str, ...]) -> Path | None:
    image_exts = {".png", ".jpg", ".jpeg", ".tga"}
    candidates = [
        p
        for p in sorted(folder.iterdir())
        if p.is_file() and p.suffix.lower() in image_exts and "unity_" not in p.name.lower()
    ]
    for kw in keywords:
        for p in candidates:
            if kw in p.stem.lower():
                return p
    return None


def pack_unity_urp_material(material_dir: Path, material_id: str, name: str | None = None) -> dict:
    """Create `unity_metallic_smoothness.png` (R=Metallic, A=1-Roughness) and `material_manifest.json`."""
    material_dir.mkdir(parents=True, exist_ok=True)

    albedo = _find_map(material_dir, ("diff", "albedo", "color", "col", "basecolor"))
    normal = _find_map(material_dir, ("nor_gl", "normalgl", "normal", "nor"))
    rough = _find_map(material_dir, ("rough", "rgh"))
    metal = _find_map(material_dir, ("metal", "met"))
    ao = _find_map(material_dir, ("ao", "ambientocclusion", "occ"))

    target_size: tuple[int, int] | None = None
    for ref in (albedo, rough, metal, normal, ao):
        if ref is not None:
            with Image.open(ref) as im:
                target_size = im.size
            break

    packed_path: Path | None = None
    if target_size is not None and (rough is not None or metal is not None):
        w, h = target_size
        metal_ch = (
            _load_gray(metal, target_size)
            if metal is not None
            else np.zeros((h, w), dtype=np.uint8)
        )
        if rough is not None:
            rough_ch = _load_gray(rough, target_size)
            smooth_ch = (255 - rough_ch).astype(np.uint8)
        else:
            smooth_ch = np.full((h, w), 64, dtype=np.uint8)

        ao_ch = (
            _load_gray(ao, target_size)
            if ao is not None
            else np.full((h, w), 255, dtype=np.uint8)
        )
        # Unity URP MetallicSmoothness: R = Metallic, G = AO (convenience), B = 0, A = Smoothness
        rgba = np.stack([metal_ch, ao_ch, np.zeros_like(metal_ch), smooth_ch], axis=-1)
        packed_path = material_dir / "unity_metallic_smoothness.png"
        Image.fromarray(rgba, mode="RGBA").save(packed_path)

    manifest = {
        "id": material_id,
        "name": name or material_id,
        "albedo": albedo.name if albedo else "",
        "normal": normal.name if normal else "",
        "ao": ao.name if ao else "",
        "roughness": rough.name if rough else "",
        "metallic": metal.name if metal else "",
        "metallic_smoothness_packed": packed_path.name if packed_path else "",
        "is_metallic": metal is not None,
    }
    manifest_path = material_dir / "material_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
