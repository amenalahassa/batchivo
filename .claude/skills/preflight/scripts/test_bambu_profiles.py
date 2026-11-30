"""Tests de l'aplatissement des profils Bambu Studio (bambu_profiles.py)."""
import json

import pytest

import bambu_profiles as bp


def write(d, sub, data):
    p = d / sub / f"{data['name']}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data), encoding="utf-8")


def test_flatten_applies_inheritance_and_templates(tmp_path):
    sysd, user = tmp_path / "system", tmp_path / "user"
    write(sysd, "machine", {"name": "fdm_machine_common", "machine_start_gcode": "G28 ; generique",
                            "bed": "1"})
    write(sysd, "machine", {"name": "A1 0.4", "inherits": "fdm_machine_common", "nozzle": "0.4"})
    write(sysd, "machine", {"name": "A1 0.4 template machine_start_gcode", "instantiation": "false",
                            "machine_start_gcode": ";===== machine: A1 ====\nG28"})
    write(user, "process", {"name": "std - calib", "inherits": "std", "speed": "200"})
    write(sysd, "process", {"name": "std", "speed": "100", "walls": "2"})
    idx = bp.load_index([sysd, user])
    m = bp.flatten(idx, "A1 0.4")
    assert m["machine_start_gcode"].startswith(";===== machine: A1")
    assert m["bed"] == "1" and m["nozzle"] == "0.4" and "inherits" not in m
    bp.check_machine(m, "A1")
    p = bp.flatten(idx, "std - calib")
    assert p == {"name": "std - calib", "speed": "200", "walls": "2"}


def test_check_machine_rejects_generic_start_gcode():
    with pytest.raises(ValueError):
        bp.check_machine({"machine_start_gcode": "G28 ; generique"}, "A1")


def test_missing_and_circular_profiles(tmp_path):
    write(tmp_path, "p", {"name": "a", "inherits": "b"})
    write(tmp_path, "p", {"name": "b", "inherits": "a"})
    idx = bp.load_index([tmp_path])
    with pytest.raises(ValueError):
        bp.flatten(idx, "a")
    with pytest.raises(KeyError):
        bp.flatten(idx, "absent")
