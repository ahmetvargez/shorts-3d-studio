"""Local shared asset catalog CRUD, search, and Unity SharedLibrary syncing."""

from __future__ import annotations

import shutil
from pathlib import Path

from common.models import AssetCatalog, AssetCatalogEntry, AssetKind
from common.paths import library_dir, unity_shared_library_dir

_KIND_TO_SUBDIR: dict[AssetKind, str] = {
    "model": "models",
    "material": "materials",
    "hdri": "hdris",
    "prefab": "prefabs",
    "sfx": "sfx",
}

_KIND_TO_UNITY_SUBDIR: dict[AssetKind, str] = {
    "model": "Models",
    "material": "Materials",
    "hdri": "HDRIs",
    "prefab": "Prefabs",
    "sfx": "Audio/SFX",
}


def catalog_path(base_dir: Path | None = None) -> Path:
    root = base_dir or library_dir()
    return root / "catalog.json"


def load_catalog(base_dir: Path | None = None) -> AssetCatalog:
    path = catalog_path(base_dir)
    if not path.exists():
        return AssetCatalog()
    return AssetCatalog.model_validate_json(path.read_text(encoding="utf-8"))


def save_catalog(catalog: AssetCatalog, base_dir: Path | None = None) -> Path:
    path = catalog_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(catalog.model_dump_json(indent=2), encoding="utf-8")
    return path


def asset_folder_for_kind(kind: AssetKind, base_dir: Path | None = None) -> Path:
    root = base_dir or library_dir()
    folder = root / _KIND_TO_SUBDIR[kind]
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def unity_relative_path(entry: AssetCatalogEntry) -> str:
    src = Path(entry.local_path)
    sub = _KIND_TO_UNITY_SUBDIR[entry.kind]
    if entry.kind == "material" and src.is_dir():
        return f"Assets/SharedLibrary/{sub}/{src.name}"
    return f"Assets/SharedLibrary/{sub}/{src.name}"


def sync_entry_to_unity(entry: AssetCatalogEntry, unity_lib_dir: Path | None = None) -> Path | None:
    """Copy a local asset file or material directory into `<UNITY_PROJECT_PATH>/Assets/SharedLibrary/`."""
    target_root = unity_lib_dir or unity_shared_library_dir()
    if target_root is None:
        return None
    src = Path(entry.local_path)
    if not src.exists():
        return None

    dst_parent = target_root / _KIND_TO_UNITY_SUBDIR[entry.kind]
    dst_parent.mkdir(parents=True, exist_ok=True)
    dst = dst_parent / src.name
    if src.is_dir():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)
    return dst


def upsert_entry(
    entry: AssetCatalogEntry,
    base_dir: Path | None = None,
    sync_unity: bool = True,
) -> AssetCatalogEntry:
    """Insert or update an entry in catalog.json and optionally sync to Unity."""
    if not entry.unity_asset_path:
        entry = entry.model_copy(update={"unity_asset_path": unity_relative_path(entry)})

    cat = load_catalog(base_dir)
    updated = [a for a in cat.assets if not (a.id == entry.id and a.kind == entry.kind)]
    updated.append(entry)
    updated.sort(key=lambda a: (a.kind, a.id))
    cat.assets = updated
    save_catalog(cat, base_dir)

    if sync_unity:
        sync_entry_to_unity(entry)
    return entry


def search_entries(
    query: str = "",
    kind: str | None = None,
    tags: list[str] | None = None,
    base_dir: Path | None = None,
) -> list[AssetCatalogEntry]:
    """Search the local shared catalog by substring query, kind, and/or tags."""
    cat = load_catalog(base_dir)
    q = query.strip().lower()
    req_tags = {t.strip().lower() for t in (tags or []) if t.strip()}

    matches: list[AssetCatalogEntry] = []
    for entry in cat.assets:
        if kind and kind != "all" and entry.kind != kind:
            continue
        entry_tags = {t.lower() for t in entry.tags}
        if req_tags and not req_tags.issubset(entry_tags):
            continue
        if q:
            haystack = " ".join([entry.id, entry.name, entry.source, *entry.tags]).lower()
            if q not in haystack and not all(tok in haystack for tok in q.split()):
                continue
        matches.append(entry)
    return matches


def sync_all_to_unity(base_dir: Path | None = None, unity_lib_dir: Path | None = None) -> int:
    """Sync every cataloged asset into Unity's `Assets/SharedLibrary/` folder."""
    target_root = unity_lib_dir or unity_shared_library_dir()
    if target_root is None:
        return 0
    cat = load_catalog(base_dir)
    count = 0
    for entry in cat.assets:
        if sync_entry_to_unity(entry, unity_lib_dir=target_root) is not None:
            count += 1
    # Also copy catalog manifest so Unity tools can inspect metadata
    src_cat = catalog_path(base_dir)
    if src_cat.exists():
        target_root.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_cat, target_root / "catalog.json")
    return count
