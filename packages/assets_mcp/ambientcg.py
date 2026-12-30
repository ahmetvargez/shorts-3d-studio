"""Async ambientCG Public API client (CC0 PBR materials)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

import httpx

from assets_mcp.catalog import asset_folder_for_kind, upsert_entry
from assets_mcp.pbr_packer import pack_unity_urp_material
from common.models import AssetCatalogEntry

AMBIENTCG_API = "https://ambientCG.com/api/v2/full_json"
USER_AGENT = "Shorts3DStudio/1.0 (https://github.com/ahmetvargez/shorts-3d-studio; 3D shorts pipeline)"


async def search_ambientcg(
    query: str,
    asset_type: str = "Material",
    limit: int = 15,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    """Search CC0 ambientCG materials via the v2 full_json endpoint."""
    params = {
        "q": query.strip(),
        "type": asset_type,
        "limit": str(max(1, min(limit, 50))),
        "include": "downloadData,tagData",
    }
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=30.0)
    assert client is not None
    try:
        resp = await client.get(AMBIENTCG_API, params=params)
        resp.raise_for_status()
        payload: dict[str, Any] = resp.json()
    finally:
        if owns_client:
            await client.aclose()

    items: list[dict[str, Any]] = []
    for asset in payload.get("foundAssets", [])[:limit]:
        dl_cats = asset.get("downloadFolders", {}).get("default", {}).get("downloadFiletypeCategories", {})
        zip_attrs = dl_cats.get("zip", {}).get("downloads", [])
        resolutions = [d.get("attribute") for d in zip_attrs if d.get("attribute")]
        items.append(
            {
                "asset_id": asset.get("assetId"),
                "name": asset.get("displayName") or asset.get("assetId"),
                "type": asset.get("dataType", asset_type),
                "tags": (asset.get("tags") or [])[:12],
                "resolutions": resolutions[:6],
                "source": "ambientcg",
                "license": "CC0",
            }
        )
    return items


async def download_ambientcg_material(
    asset_id: str,
    resolution: str = "1K-PNG",
    base_dir: Path | None = None,
    sync_unity: bool = True,
    client: httpx.AsyncClient | None = None,
) -> AssetCatalogEntry:
    """Download an ambientCG PBR material ZIP, unpack maps, and pack Unity URP Smoothness."""
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=60.0)
    assert client is not None
    try:
        resp = await client.get(
            AMBIENTCG_API,
            params={"id": asset_id, "include": "downloadData,tagData"},
        )
        resp.raise_for_status()
        found = resp.json().get("foundAssets", [])
        if not found:
            raise ValueError(f"ambientCG asset '{asset_id}' not found")
        asset = found[0]
        downloads = (
            asset.get("downloadFolders", {})
            .get("default", {})
            .get("downloadFiletypeCategories", {})
            .get("zip", {})
            .get("downloads", [])
        )
        chosen = next(
            (d for d in downloads if str(d.get("attribute", "")).lower() == resolution.lower()),
            None,
        ) or (downloads[0] if downloads else None)
        if not chosen or not chosen.get("fullDownloadPath"):
            raise ValueError(f"No ZIP download found for ambientCG asset '{asset_id}'")

        zip_resp = await client.get(chosen["fullDownloadPath"])
        zip_resp.raise_for_status()
    finally:
        if owns_client:
            await client.aclose()

    slug = asset_id.lower()
    mat_dir = asset_folder_for_kind("material", base_dir) / slug
    mat_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
        for member in zf.namelist():
            name = Path(member).name
            if not name or member.endswith("/"):
                continue
            if Path(name).suffix.lower() in {".png", ".jpg", ".jpeg"}:
                (mat_dir / name).write_bytes(zf.read(member))

    pack_unity_urp_material(mat_dir, material_id=slug, name=asset.get("displayName") or asset_id)

    entry = AssetCatalogEntry(
        id=slug,
        name=asset.get("displayName") or asset_id,
        kind="material",
        source="ambientcg",
        license="CC0",
        tags=[slug, resolution.lower(), "ambientcg", *(asset.get("tags") or [])[:8]],
        local_path=str(mat_dir),
    )
    return upsert_entry(entry, base_dir=base_dir, sync_unity=sync_unity)
