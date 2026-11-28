"""Read a Bambu Studio sliced project (.gcode.3mf) for a Preflight review (spec 012).

This is the one place a review's plate figures come from. A sliced project is
a zip holding, per plate N, ``Metadata/plate_N.gcode`` (toolpaths, with a header
giving the layer count and height), ``Metadata/plate_N.json`` (each object's
name and footprint on the bed), ``Metadata/plate_N.png`` (the slicer's image) and,
for all plates, ``Metadata/slice_info.config`` (predicted time in seconds,
filament weight in grams, whether supports were used, warnings).

Only what the file says is returned: a figure the file does not carry is
``None``, never estimated.
"""

import io
import json
import logging
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

_PLATE_GCODE = re.compile(r"^Metadata/plate_(\d+)\.gcode$")
_HEADER_BYTES = 16 * 1024


class SlicedFileError(Exception):
    """The file is not a sliced project this reader understands."""


@dataclass
class PlateReading:
    """One plate as the slicer recorded it."""

    index: int
    print_time_s: Optional[int] = None
    weight_g: Optional[float] = None
    support_used: Optional[bool] = None
    layer_count: Optional[int] = None
    max_z_mm: Optional[float] = None
    warnings: list[dict] = field(default_factory=list)
    objects: list[dict] = field(default_factory=list)
    image_png: Optional[bytes] = None


@dataclass
class SlicedFileReading:
    """What a sliced project says about itself and its plates."""

    slicer: Optional[str]
    plates: list[PlateReading]


def _number(value: Optional[str], kind=float):
    if value is None:
        return None
    try:
        return kind(value)
    except (TypeError, ValueError):
        return None


def _slice_info(zf: zipfile.ZipFile) -> tuple[Optional[str], dict[int, ET.Element]]:
    try:
        root = ET.fromstring(zf.read("Metadata/slice_info.config"))
    except KeyError:
        return None, {}
    except ET.ParseError:
        logger.warning("slice_info.config is not valid XML; plate figures left empty")
        return None, {}
    slicer = None
    for item in root.iter("header_item"):
        if item.get("key") == "X-BBL-Client-Version":
            slicer = f"Bambu Studio {item.get('value')}"
    plates: dict[int, ET.Element] = {}
    for plate in root.iter("plate"):
        meta = {m.get("key"): m.get("value") for m in plate.findall("metadata")}
        index = _number(meta.get("index"), int)
        if index is not None:
            plates[index] = plate
    return slicer, plates


def _plate_from_info(reading: PlateReading, plate: ET.Element) -> None:
    meta = {m.get("key"): m.get("value") for m in plate.findall("metadata")}
    reading.print_time_s = _number(meta.get("prediction"), int)
    reading.weight_g = _number(meta.get("weight"))
    support = meta.get("support_used")
    reading.support_used = None if support is None else support.lower() == "true"
    seen = set()
    for warning in plate.findall("warning"):
        entry = (warning.get("msg") or "", warning.get("level"), warning.get("error_code"))
        if entry[0] and entry not in seen:
            seen.add(entry)
            reading.warnings.append(
                {"msg": entry[0], "level": _number(entry[1], int), "code": entry[2]}
            )


def _plate_objects(zf: zipfile.ZipFile, index: int) -> list[dict]:
    try:
        data = json.loads(zf.read(f"Metadata/plate_{index}.json"))
    except (KeyError, ValueError):
        return []
    objects = []
    for obj in data.get("bbox_objects") or []:
        bbox = obj.get("bbox")
        name = obj.get("name")
        if not name or not isinstance(bbox, list) or len(bbox) != 4:
            continue
        objects.append(
            {
                "name": str(name),
                "bbox": [round(float(v), 2) for v in bbox],
                "area_mm2": _number(obj.get("area")),
            }
        )
    return objects


def _gcode_header(zf: zipfile.ZipFile, index: int) -> tuple[Optional[int], Optional[float]]:
    with zf.open(f"Metadata/plate_{index}.gcode") as handle:
        head = handle.read(_HEADER_BYTES).decode("utf-8", errors="replace")
    layers = re.search(r";\s*total layer number:\s*(\d+)", head)
    max_z = re.search(r";\s*max_z_height:\s*([\d.]+)", head)
    return (
        int(layers.group(1)) if layers else None,
        float(max_z.group(1)) if max_z else None,
    )


def read_sliced_file(content: bytes) -> SlicedFileReading:
    """Read a .gcode.3mf; refuse a file with no sliced plate."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise SlicedFileError("This file is not a 3MF package (zip).") from exc
    with zf:
        indexes = sorted(
            int(m.group(1)) for name in zf.namelist() if (m := _PLATE_GCODE.match(name))
        )
        if not indexes:
            raise SlicedFileError(
                "No sliced plate in this file (no Metadata/plate_N.gcode): upload the "
                "Bambu Studio export « Export plate sliced file » (.gcode.3mf)."
            )
        slicer, info = _slice_info(zf)
        plates = []
        for index in indexes:
            reading = PlateReading(index=index)
            if index in info:
                _plate_from_info(reading, info[index])
            reading.objects = _plate_objects(zf, index)
            reading.layer_count, reading.max_z_mm = _gcode_header(zf, index)
            try:
                reading.image_png = zf.read(f"Metadata/plate_{index}.png")
            except KeyError:
                reading.image_png = None
            plates.append(reading)
    return SlicedFileReading(slicer=slicer, plates=plates)
