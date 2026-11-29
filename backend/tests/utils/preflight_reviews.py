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


def mp4_bytes(size: int = 2048) -> bytes:
    """Bytes that open like an MP4 (an ``ftyp`` box first), for upload tests (spec 013)."""
    ftyp = (24).to_bytes(4, "big") + b"ftypisom" + b"\x00\x00\x02\x00" + b"isomiso2"
    return ftyp + b"\x00" * max(0, size - len(ftyp))


def scenario_json() -> dict:
    """What ``sim.py render`` writes next to a scenario video (spec 013 contract)."""
    return {
        "scenario": "porter",
        "variant": "as_modelled",
        "duration_s": 4.0,
        "fps": 30,
        "camera": {"azimuth": 135, "elevation": -20},
        "results": {
            "grip_peak_n": 41.3,
            "pivot_peak_n": {"pivot_1": 22.4, "pivot_2": 18.0, "pivot_3": 5.1},
            "payloads": {"sac": {"drift_mm": 3.2, "lost": False}},
            "fold_distance_mm": 0.4,
        },
        "events": [
            {"t": 1.2, "kind": "peak", "label": "pic poignée", "pivot": None, "value_n": 41.3},
            {"t": 3.0, "kind": "release", "label": "lâcher", "pivot": None, "value_n": None},
        ],
    }


FEA = [
    {
        "name": "axe",
        "force_n": 22.4,
        "von_mises_mpa_p995": 18.2,
        "allowable_mpa": 30.0,
        "margin": 1.65,
        "max_disp_mm": 0.12,
    }
]
