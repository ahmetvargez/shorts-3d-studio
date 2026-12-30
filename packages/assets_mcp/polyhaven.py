"""Async Poly Haven Public API client (CC0 models, PBR textures, HDRIs)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from assets_mcp.catalog import asset_folder_for_kind, upsert_entry
from assets_mcp.pbr_packer import pack_unity_urp_material
from common.models import AssetCatalogEntry, AssetKind

POLYHAVEN_API = "https://api.polyhaven.com"
USER_AGENT = "Shorts3DStudio/1.0 (https://github.com/ahmetvargez/shorts-3d-studio; 3D shorts pipeline)"

_TYPE_TO_KIND: dict[str, AssetKind] = {
    "models": "model",
    "model": "model",
    "textures": "material",
    "texture": "material",
    "hdris": "hdri",
    "hdri": "hdri",
}


def _normalize_api_type(asset_type: str) -> str:
    t = asset_type.strip().lower()
    if t in ("model", "models"):
        return "models"
    if t in ("texture", "textures", "material", "materials"):
        return "textures"
    if t in ("hdri", "hdris"):
        return "hdris"
    return "all"


async def search_polyhaven(
    query: str,
    asset_type: str = "all",
    limit: int = 15,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    """Search CC0 Poly Haven assets by keyword and type."""
    api_type = _normalize_api_type(asset_type)
    params = {} if api_type == "all" else {"t": api_type}
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=30.0)
    assert client is not None
    try:
        resp = await client.get(f"{POLYHAVEN_API}/assets", params=params)
        resp.raise_for_status()
        data: dict[str, dict[str, Any]] = resp.json()
    finally:
        if owns_client:
            await client.aclose()

    tokens = [tok for tok in query.strip().lower().split() if tok]
    matches: list[dict[str, Any]] = []
    for slug, info in data.items():
        name = str(info.get("name", slug))
        cats = info.get("categories", []) or []
        tags = info.get("tags", []) or []
        haystack = " ".join([slug, name, *cats, *tags]).lower()
        if tokens and not all(tok in haystack for tok in tokens):
            continue
        type_num = info.get("type", 0)
        resolved_type = {0: "hdris", 1: "textures", 2: "models"}.get(type_num, api_type)
        matches.append(
            {
                "slug": slug,
                "name": name,
                "type": resolved_type,
                "categories": cats,
                "tags": tags[:12],
                "download_count": info.get("download_count", 0),
                "source": "polyhaven",
                "license": "CC0",
            }
        )

    matches.sort(key=lambda item: item["download_count"], reverse=True)
    return matches[: max(1, limit)]


async def _download_file(client: httpx.AsyncClient, url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    resp = await client.get(url)
    resp.raise_for_status()
    dest.write_bytes(resp.content)


async def download_polyhaven_asset(
    slug: str,
    asset_type: str = "textures",
    resolution: str = "1k",
    base_dir: Path | None = None,
    sync_unity: bool = True,
    client: httpx.AsyncClient | None = None,
) -> AssetCatalogEntry:
    """Download a Poly Haven model (glTF), PBR texture set, or HDRI and register it."""
    norm_type = _normalize_api_type(asset_type)
    kind: AssetKind = _TYPE_TO_KIND.get(norm_type, "material")

    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=60.0)
    assert client is not None
    try:
        resp = await client.get(f"{POLYHAVEN_API}/files/{slug}")
        resp.raise_for_status()
        manifest: dict[str, Any] = resp.json()

        if kind == "hdri":
            hdri_node = manifest.get("hdri", {}).get(resolution, {})
            file_info = hdri_node.get("hdr") or hdri_node.get("exr")
            if not file_info:
                raise ValueError(f"No {resolution} HDR/EXR file found for Poly Haven HDRI '{slug}'")
            ext = ".hdr" if "hdr" in hdri_node else ".exr"
            dest = asset_folder_for_kind("hdri", base_dir) / f"{slug}_{resolution}{ext}"
            await _download_file(client, file_info["url"], dest)
            local_path = str(dest)

        elif kind == "model":
            gltf_node = manifest.get("gltf", {}).get(resolution, {}).get("gltf")
            if not gltf_node:
                raise ValueError(f"No {resolution} glTF file found for Poly Haven model '{slug}'")
            model_dir = asset_folder_for_kind("model", base_dir) / slug
            gltf_dest = model_dir / Path(gltf_node["url"]).name
            await _download_file(client, gltf_node["url"], gltf_dest)
            includes = gltf_node.get("include", {}) or {}
            for rel_path, inc_info in includes.items():
                await _download_file(client, inc_info["url"], model_dir / rel_path)
            local_path = str(gltf_dest)

        else:  # material / PBR texture set
            mat_dir = asset_folder_for_kind("material", base_dir) / slug
            mat_dir.mkdir(parents=True, exist_ok=True)
            map_keys = ("Diffuse", "nor_gl", "Rough", "Metal", "ao")
            downloaded = 0
            for map_key in map_keys:
                res_node = manifest.get(map_key, {}).get(resolution, {})
                file_info = res_node.get("png") or res_node.get("jpg")
                if not file_info:
                    continue
                ext = ".png" if "png" in res_node else ".jpg"
                dest = mat_dir / f"{slug}_{map_key.lower()}{ext}"
                await _download_file(client, file_info["url"], dest)
                downloaded += 1
            if downloaded == 0:
                raise ValueError(f"No {resolution} PBR maps found for Poly Haven texture '{slug}'")
            pack_unity_urp_material(mat_dir, material_id=slug, name=slug.replace("_", " ").title())
            local_path = str(mat_dir)
    finally:
        if owns_client:
            await client.aclose()

    entry = AssetCatalogEntry(
        id=slug,
        name=slug.replace("_", " ").title(),
        kind=kind,
        source="polyhaven",
        license="CC0",
        tags=[norm_type, resolution, "polyhaven", *slug.split("_")],
        local_path=local_path,
        metadata={"attribution": "Powered by Poly Haven (https://polyhaven.com)"},
    )
    return upsert_entry(entry, base_dir=base_dir, sync_unity=sync_unity)
