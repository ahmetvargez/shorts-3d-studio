"""Reusable Blender Python snippet to normalize and export custom props to the shared library.

Run inside Blender (or via `mcp-for-blender`'s `execute_blender_code` tool):
    import sys; sys.path.append('/path/to/shorts-3d-studio/blender')
    from export_to_library import export_selected_to_glb
    info = export_selected_to_glb("exhaust_fan", "/path/to/shorts-3d-studio/library/models")
    print(info)
"""

from __future__ import annotations

import json
from pathlib import Path


def export_selected_to_glb(
    asset_id: str,
    output_dir: str,
    apply_scale: bool = True,
    center_bottom_pivot: bool = True,
) -> str:
    """Normalize selected Blender mesh objects (1u=1m, Y-up GLB, bottom-center pivot) and export."""
    import bpy  # type: ignore[import-not-found]
    from mathutils import Vector  # type: ignore[import-not-found]

    selected = [obj for obj in bpy.context.selected_objects if obj.type == "MESH"]
    if not selected:
        raise RuntimeError("No mesh objects selected for export.")

    bpy.ops.object.transform_apply(location=False, rotation=True, scale=apply_scale)

    # Compute combined world bounding box
    corners = []
    for obj in selected:
        for corner in obj.bound_box:
            corners.append(obj.matrix_world @ Vector(corner))

    min_x = min(v.x for v in corners)
    max_x = max(v.x for v in corners)
    min_y = min(v.y for v in corners)
    max_y = max(v.y for v in corners)
    min_z = min(v.z for v in corners)
    max_z = max(v.z for v in corners)

    size_blender = [round(max_x - min_x, 4), round(max_y - min_y, 4), round(max_z - min_z, 4)]

    if center_bottom_pivot:
        offset = Vector(((min_x + max_x) * 0.5, (min_y + max_y) * 0.5, min_z))
        for obj in selected:
            if obj.parent is None:
                obj.location -= offset

    out_path = Path(output_dir).expanduser().resolve() / f"{asset_id}.glb"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        use_selection=True,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
    )

    # Convert Blender (X, Y, Z-up) size to Unity (X, Z-up->Y, Y->Z)
    bounds_unity = [size_blender[0], size_blender[2], size_blender[1]]
    return json.dumps(
        {
            "asset_id": asset_id,
            "kind": "model",
            "source": "blender_mcp",
            "file_path": str(out_path),
            "bounds_meters": bounds_unity,
            "pivot": "bottom_center" if center_bottom_pivot else "origin",
        },
        indent=2,
    )
