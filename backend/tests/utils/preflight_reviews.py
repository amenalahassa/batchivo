"""Builders for Preflight review tests (spec 012): a small Bambu sliced project."""

import io
import json
import zipfile

from PIL import Image


def png_bytes(size: tuple[int, int] = (8, 8)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (0, 174, 66)).save(buffer, format="PNG")
    return buffer.getvalue()


def _slice_info(plates: list[dict]) -> str:
    blocks = []
    for p in plates:
        warnings = "".join(
            f'<warning msg="{w}" level="2" error_code ="10018003"  />'
            for w in p.get("warnings", [])
        )
        blocks.append(
            "<plate>"
            f'<metadata key="index" value="{p["index"]}"/>'
            f'<metadata key="prediction" value="{p["time_s"]}"/>'
            f'<metadata key="weight" value="{p["weight_g"]}"/>'
            f'<metadata key="support_used" value="{"true" if p.get("support") else "false"}"/>'
            f"{warnings}</plate>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?><config><header>'
        '<header_item key="X-BBL-Client-Version" value="02.08.02.61"/></header>'
        + "".join(blocks)
        + "</config>"
    )


def sliced_3mf(plates: list[dict] | None = None) -> bytes:
    """A .gcode.3mf with the plates given (index, time_s, weight_g, support, objects, layers)."""
    plates = plates or [
        {
            "index": 1,
            "time_s": 3600,
            "weight_g": 12.5,
            "support": True,
            "layers": 40,
            "warnings": ["not_support_traditional_timelapse"],
            "objects": [
                {"name": "o_Bone.stl", "bbox": [10, 10, 21, 21]},
                {"name": "o_Bone.stl", "bbox": [30, 10, 41, 21]},
                {"name": "o_Plate.stl", "bbox": [50, 50, 150, 90]},
            ],
        },
        {"index": 2, "time_s": 600, "weight_g": 2.0, "layers": 10, "objects": []},
    ]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("Metadata/slice_info.config", _slice_info(plates))
        for p in plates:
            n = p["index"]
            zf.writestr(
                f"Metadata/plate_{n}.gcode",
                "; HEADER_BLOCK_START\n; BambuStudio 02.08.02.61\n"
                f"; total layer number: {p['layers']}\n; max_z_height: {p['layers'] * 0.2:.2f}\n"
                "; HEADER_BLOCK_END\nG1 X10 Y10 Z0.2 E1\n",
            )
            zf.writestr(
                f"Metadata/plate_{n}.json",
                json.dumps(
                    {
                        "bbox_objects": [
                            {"name": o["name"], "bbox": o["bbox"], "area": 100.0}
                            for o in p["objects"]
                        ]
                    }
                ),
            )
            zf.writestr(f"Metadata/plate_{n}.png", png_bytes())
    return buffer.getvalue()
