"""FastMCP stdio server exposing the shared CC0 3D Asset, Material & SFX Library."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from assets_mcp import ambientcg, catalog, polyhaven, sfx_resolver, sfx_synth
from common.models import AssetCatalogEntry, AssetKind
from common.paths import repo_root

mcp = MCPServer("shorts-assets")

STARTER_POLYHAVEN_MATERIALS = [
    "concrete_wall_008",
    "painted_concrete",
    "rusty_metal_02",
    "corrugated_iron",
    "red_bricks_04",
    "wood_planks",
    "brown_mud_02",
    "forest_ground_04",
    "metal_plate",
]


@mcp.tool()
def search_local_library(query: str = "", kind: str = "all", tags: list[str] | None = None) -> list[dict[str, Any]]:
    """Search the local shared asset catalog first so models, materials, HDRIs, and SFX are reused."""
    return [e.model_dump() for e in catalog.search_entries(query=query, kind=kind, tags=tags)]


@mcp.tool()
async def search_polyhaven(query: str, asset_type: str = "all", limit: int = 15) -> list[dict[str, Any]]:
    """Search free CC0 models, PBR textures, and HDRIs from Poly Haven (no API key required)."""
    return await polyhaven.search_polyhaven(query=query, asset_type=asset_type, limit=limit)


@mcp.tool()
async def download_polyhaven_asset(slug: str, asset_type: str = "textures", resolution: str = "1k") -> dict[str, Any]:
    """Download a CC0 Poly Haven asset, pack Unity URP maps if material, and register in catalog.json."""
    entry = await polyhaven.download_polyhaven_asset(slug=slug, asset_type=asset_type, resolution=resolution)
    return entry.model_dump()


@mcp.tool()
async def search_ambientcg(query: str, asset_type: str = "Material", limit: int = 15) -> list[dict[str, Any]]:
    """Search free CC0 PBR materials from ambientCG (2,000+ textures)."""
    return await ambientcg.search_ambientcg(query=query, asset_type=asset_type, limit=limit)


@mcp.tool()
async def download_ambientcg_material(asset_id: str, resolution: str = "1K-PNG") -> dict[str, Any]:
    """Download & unpack an ambientCG CC0 PBR material, pack Unity URP Smoothness, and register it."""
    entry = await ambientcg.download_ambientcg_material(asset_id=asset_id, resolution=resolution)
    return entry.model_dump()


@mcp.tool()
def generate_starter_sfx(overwrite: bool = False, also_copy_to_unity_package: bool = True) -> list[dict[str, Any]]:
    """Generate 10 clean procedural CC0 WAV sound effects and register them in the shared catalog."""
    sfx_dir = catalog.asset_folder_for_kind("sfx")
    generated = sfx_synth.generate_starter_sfx_files(sfx_dir, overwrite=overwrite)
    sample_dir = repo_root() / "unity-package" / "Samples~" / "StarterSFX"
    if also_copy_to_unity_package:
        sample_dir.mkdir(parents=True, exist_ok=True)

    registered: list[dict[str, Any]] = []
    for item in generated:
        src = Path(item["path"])
        if also_copy_to_unity_package:
            shutil.copy2(src, sample_dir / src.name)
        entry = AssetCatalogEntry(
            id=item["id"],
            name=item["name"],
            kind="sfx",
            source="procedural",
            license="CC0",
            tags=item["tags"],
            local_path=str(src),
            duration_s=item["duration_s"],
            loopable=item["loopable"],
        )
        registered.append(catalog.upsert_entry(entry).model_dump())
    return registered


@mcp.tool()
async def get_or_create_sfx(
    sfx_id: str,
    prompt: str = "",
    duration_s: float | None = None,
    loopable: bool | None = None,
    backend: str = "auto",
) -> dict[str, Any]:
    """Resolve an SFX via 4 tiers: Local Cache -> ElevenLabs SFX -> Freesound CC0 -> Procedural Synth."""
    return await sfx_resolver.resolve_or_generate_sfx(
        sfx_id=sfx_id,
        prompt=prompt,
        duration_s=duration_s,
        loopable=loopable,
        backend=backend,
    )


@mcp.tool()
async def ensure_storyboard_sfx(storyboard_path: str, backend: str = "auto") -> dict[str, Any]:
    """Auto-resolve/generate every missing SFX referenced in a storyboard and sync to Unity."""
    return await sfx_resolver.ensure_storyboard_sfx(
        storyboard_path=Path(storyboard_path).expanduser().resolve(),
        backend=backend,
    )


@mcp.tool()
def register_custom_asset(
    asset_id: str,
    name: str,
    kind: AssetKind,
    file_path: str,
    tags: list[str] | None = None,
    bounds_meters: list[float] | None = None,
    source: str = "blender_mcp",
    loopable: bool = False,
) -> dict[str, Any]:
    """Register a custom 3D prop exported from Blender MCP or custom SFX so future videos reuse it."""
    entry = AssetCatalogEntry(
        id=asset_id,
        name=name,
        kind=kind,
        source=source,
        license="CC0",
        tags=tags or [kind, source],
        local_path=str(Path(file_path).expanduser().resolve()),
        bounds_meters=bounds_meters,
        loopable=loopable,
    )
    return catalog.upsert_entry(entry).model_dump()


@mcp.tool()
async def seed_starter_library(include_online: bool = True, resolution: str = "1k") -> dict[str, Any]:
    """Bootstrap the shared library with procedural starter SFX and curated CC0 Poly Haven materials."""
    sfx_items = generate_starter_sfx(overwrite=False, also_copy_to_unity_package=True)
    downloaded_materials: list[str] = []
    errors: list[str] = []

    if include_online:
        for slug in STARTER_POLYHAVEN_MATERIALS:
            try:
                await polyhaven.download_polyhaven_asset(slug=slug, asset_type="textures", resolution=resolution)
                downloaded_materials.append(slug)
            except Exception as exc:  # pragma: no cover - network dependent
                errors.append(f"{slug}: {exc}")

    return {
        "sfx_count": len(sfx_items),
        "materials_downloaded": downloaded_materials,
        "errors": errors,
    }


def main() -> None:
    """CLI entry point for `shorts-assets-mcp`."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
