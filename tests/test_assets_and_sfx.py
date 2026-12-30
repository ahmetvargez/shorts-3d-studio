"""Tests for procedural SFX synth, PBR map packer, catalog CRUD, and mocked Poly Haven/ambientCG clients."""

from __future__ import annotations

import io
import json
import wave
import zipfile
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

from assets_mcp import ambientcg, catalog, pbr_packer, polyhaven, sfx_synth
from common.models import AssetCatalogEntry


def test_generate_starter_sfx_creates_valid_wavs(tmp_path: Path) -> None:
    items = sfx_synth.generate_starter_sfx_files(tmp_path, overwrite=True)
    assert len(items) == 10
    ids = {i["id"] for i in items}
    assert {"pop", "whoosh", "thud_concrete", "alarm_toxic", "rain_storm_loop", "water_drain_loop", "success_chime"} <= ids
    for item in items:
        p = Path(item["path"])
        assert p.exists()
        with wave.open(str(p), "rb") as wf:
            assert wf.getframerate() == 44_100
            assert wf.getnchannels() == 1
            assert wf.getnframes() > 1000


def test_pbr_packer_inverts_roughness_to_smoothness(tmp_path: Path) -> None:
    mat_dir = tmp_path / "concrete"
    mat_dir.mkdir()
    Image.fromarray(np.full((8, 8, 3), 128, dtype=np.uint8)).save(mat_dir / "concrete_diff.png")
    Image.fromarray(np.full((8, 8), 200, dtype=np.uint8)).save(mat_dir / "concrete_rough.png")
    Image.fromarray(np.full((8, 8), 50, dtype=np.uint8)).save(mat_dir / "concrete_metal.png")

    manifest = pbr_packer.pack_unity_urp_material(mat_dir, "concrete", "Concrete")
    assert manifest["metallic_smoothness_packed"] == "unity_metallic_smoothness.png"
    assert manifest["is_metallic"] is True

    packed = np.asarray(Image.open(mat_dir / "unity_metallic_smoothness.png"))
    assert packed.shape == (8, 8, 4)
    assert int(packed[0, 0, 0]) == 50       # Metallic in R
    assert int(packed[0, 0, 3]) == 55       # Smoothness = 255 - 200 in A


def test_catalog_upsert_search_and_unity_sync(tmp_path: Path) -> None:
    lib_dir = tmp_path / "lib"
    unity_lib = tmp_path / "Unity" / "Assets" / "SharedLibrary"
    model_file = tmp_path / "fan.glb"
    model_file.write_bytes(b"glTF-mock")

    entry = AssetCatalogEntry(
        id="exhaust_fan",
        name="Industrial Exhaust Fan",
        kind="model",
        source="blender_mcp",
        tags=["fan", "bunker", "ventilation"],
        local_path=str(model_file),
    )
    saved = catalog.upsert_entry(entry, base_dir=lib_dir, sync_unity=False)
    assert saved.unity_asset_path == "Assets/SharedLibrary/Models/fan.glb"

    hits = catalog.search_entries(query="bunker", kind="model", base_dir=lib_dir)
    assert len(hits) == 1 and hits[0].id == "exhaust_fan"

    synced = catalog.sync_all_to_unity(base_dir=lib_dir, unity_lib_dir=unity_lib)
    assert synced == 1
    assert (unity_lib / "Models" / "fan.glb").exists()
    assert (unity_lib / "catalog.json").exists()


async def test_polyhaven_search_and_download_mocked(tmp_path: Path) -> None:
    img_buf = io.BytesIO()
    Image.fromarray(np.full((4, 4, 3), 100, dtype=np.uint8)).save(img_buf, format="PNG")
    png_bytes = img_buf.getvalue()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/assets":
            return httpx.Response(
                200,
                json={
                    "concrete_wall_008": {
                        "name": "Concrete Wall 008",
                        "type": 1,
                        "categories": ["concrete"],
                        "tags": ["wall", "bunker"],
                        "download_count": 9000,
                    }
                },
            )
        if request.url.path == "/files/concrete_wall_008":
            return httpx.Response(
                200,
                json={
                    "Diffuse": {"1k": {"png": {"url": "https://cdn.example/diff.png"}}},
                    "Rough": {"1k": {"png": {"url": "https://cdn.example/rough.png"}}},
                },
            )
        return httpx.Response(200, content=png_bytes)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        results = await polyhaven.search_polyhaven("concrete", asset_type="textures", client=client)
        assert results[0]["slug"] == "concrete_wall_008"

        entry = await polyhaven.download_polyhaven_asset(
            "concrete_wall_008", asset_type="textures", resolution="1k", base_dir=tmp_path, sync_unity=False, client=client
        )
        assert entry.kind == "material"
        assert (Path(entry.local_path) / "material_manifest.json").exists()


async def test_ambientcg_search_and_download_mocked(tmp_path: Path) -> None:
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        img_buf = io.BytesIO()
        Image.fromarray(np.full((4, 4, 3), 90, dtype=np.uint8)).save(img_buf, format="PNG")
        zf.writestr("Concrete034_1K-PNG_Color.png", img_buf.getvalue())
        zf.writestr("Concrete034_1K-PNG_Roughness.png", img_buf.getvalue())
    zip_bytes = zip_buf.getvalue()

    def handler(request: httpx.Request) -> httpx.Response:
        if "ambientcg.com/api/v2/full_json" in str(request.url).lower():
            return httpx.Response(
                200,
                json={
                    "foundAssets": [
                        {
                            "assetId": "Concrete034",
                            "displayName": "Concrete 034",
                            "dataType": "Material",
                            "tags": ["concrete", "raw"],
                            "downloadFolders": {
                                "default": {
                                    "downloadFiletypeCategories": {
                                        "zip": {
                                            "downloads": [
                                                {"attribute": "1K-PNG", "fullDownloadPath": "https://cdn.example/c.zip"}
                                            ]
                                        }
                                    }
                                }
                            },
                        }
                    ]
                },
            )
        return httpx.Response(200, content=zip_bytes)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        hits = await ambientcg.search_ambientcg("concrete", client=client)
        assert hits[0]["asset_id"] == "Concrete034"

        entry = await ambientcg.download_ambientcg_material(
            "Concrete034", resolution="1K-PNG", base_dir=tmp_path, sync_unity=False, client=client
        )
        assert entry.id == "concrete034"
        assert (Path(entry.local_path) / "unity_metallic_smoothness.png").exists()
