"""Reading a Bambu sliced project and checking meshes for Preflight reviews (spec 012)."""

import io
import zipfile

import pytest

from app.schemas.preflight_review import AnchorIn, ItemIn
from app.services.preflight_review_service import looks_like_stl
from app.services.preflight_review_slices import SlicedFileError, read_sliced_file
from tests.fixtures.model_files import block_stl
from tests.utils.preflight_reviews import sliced_3mf


def test_reads_every_plate():
    reading = read_sliced_file(sliced_3mf())
    assert reading.slicer == "Bambu Studio 02.08.02.61"
    first, second = reading.plates
    assert (first.index, first.print_time_s, first.weight_g, first.support_used) == (
        1,
        3600,
        12.5,
        True,
    )
    assert (first.layer_count, first.max_z_mm) == (40, 8.0)
    assert first.objects[2] == {
        "name": "o_Plate.stl",
        "bbox": [50.0, 50.0, 150.0, 90.0],
        "area_mm2": 100.0,
    }
    assert first.warnings == [
        {"msg": "not_support_traditional_timelapse", "level": 2, "code": "10018003"}
    ]
    assert first.image_png[:4] == b"\x89PNG"
    assert second.support_used is False and second.objects == []


def test_missing_metadata_is_left_empty_not_guessed():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("Metadata/plate_3.gcode", "G1 X1\n")
    reading = read_sliced_file(buffer.getvalue())
    plate = reading.plates[0]
    assert reading.slicer is None and plate.index == 3
    assert plate.print_time_s is None and plate.weight_g is None and plate.support_used is None
    assert plate.layer_count is None and plate.objects == [] and plate.image_png is None


@pytest.mark.parametrize("content", [b"not a zip", b""])
def test_not_a_package_is_refused(content):
    with pytest.raises(SlicedFileError, match="zip"):
        read_sliced_file(content)


def test_a_project_without_plates_is_refused():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("3D/3dmodel.model", "<model/>")
    with pytest.raises(SlicedFileError, match="plate_N.gcode"):
        read_sliced_file(buffer.getvalue())


def test_stl_sniffing():
    assert looks_like_stl(block_stl())
    assert looks_like_stl(b"solid x\n facet normal 0 0 1\n outer loop\n")
    assert not looks_like_stl(b"\x00" * 84)  # zero triangles
    assert not looks_like_stl(b"hello world")


def test_anchor_rules():
    assert AnchorIn(part_key="unit_00", position=[1, 2, 3]).position == [1.0, 2.0, 3.0]
    # A point clicked on a plate's bed, in mm.
    assert AnchorIn(plate_key="a#1", position=[10, 20, 0.4]).position == [10.0, 20.0, 0.4]
    for bad in (
        {},
        {"part_key": "a", "plate_key": "a#1"},
        {"part_key": "a", "object_name": "o"},
        {"plate_key": "a#1", "position": [1, 2, 3], "normal": [0, 0, 1]},
        {"plate_key": "a#1", "position": [0.5, 0.5]},
        {"part_key": "a", "normal": [0, 0, 1]},
        {"part_key": "a", "position": [1, float("nan"), 3]},
        {"plate_key": "no-index"},
    ):
        with pytest.raises(ValueError):
            AnchorIn(**bad)


def test_item_rules():
    item = ItemIn(kind="finding", number=1, title="x", rule_ids=[" fit.snap.strain ", ""])
    assert item.rule_ids == ["fit.snap.strain"]
    with pytest.raises(ValueError):
        ItemIn(kind="question", number=1, title="x", answers=[1])
