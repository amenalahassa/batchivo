"""Tests de la nomenclature (codes.py)."""
import pytest

import codes


def _solid(i, label, vol, c, size=10):
    h = size / 2
    return {"index": i, "label": label, "volume_cm3": vol, "centroid_mm": list(c),
            "bbox_mm": [[c[0] - h, c[1] - h, c[2] - h], [c[0] + h, c[1] + h, c[2] + h]]}


def _inv():
    return {"slug": "porte-sac-v3", "solids": [
        _solid(0, "bras", 3.43, (0, 0, 0)), _solid(1, "axe", 1.77, (0, 0, 8)),
        _solid(2, "bras", 3.43, (100, 0, 0)), _solid(3, "axe", 1.77, (100, 0, 8)),
        _solid(4, "module", 41.5, (50, -80, 0), size=40)]}


def _units():
    return {"units": [{"idx": [0, 1]}, {"idx": [2, 3]}, {"idx": [4]}]}


def test_model_code():
    assert codes.model_code("porte-sac-v3") == "PSV3"
    assert codes.model_code("porteur-escalade") == "PE"
    assert codes.model_code("x") == "XX"


def test_position_words_front_minus_y():
    w = codes.position_words([10, -10, 5], [0, 0, 0], [10, 10, 10], front="-y")
    assert w == ["haut", "avant", "droite"]
    assert codes.position_words([0, 0, 0], [0, 0, 0], [10, 10, 10]) == []


def test_assign_codes_names_and_bodies():
    res = codes.assign(_inv(), _units(), name="Porte-sac")
    assert res["model"] == {"code": "PSV3", "name": "Porte-sac"}
    cs = [p["code"] for p in res["pieces"]]
    assert cs == ["PSV3-P01", "PSV3-P02", "PSV3-P03"]
    p1 = res["pieces"][0]
    assert p1["name"].startswith("Bras avec axe") and "gauche" in p1["name"]
    assert "droite" in res["pieces"][1]["name"]
    assert [b["code"] for b in p1["bodies"]] == ["PSV3-P01.1", "PSV3-P01.2"]
    assert p1["bodies"][0]["name"] == "bras" and p1["bodies"][0]["solid_index"] == 0


def test_codes_are_stable_and_never_reused():
    first = codes.assign(_inv(), _units())
    first["pieces"][0]["name"], first["pieces"][0]["name_locked"] = "Bras gauche", True
    first["tests"] = [{"code": "PSV3-T01"}]
    inv = _inv()
    for s in inv["solids"]:
        s["centroid_mm"][2] += 3  # nouvelle pose : les pièces bougent un peu
    inv["solids"] = [s for s in inv["solids"] if s["index"] != 4]  # le module disparaît
    inv["solids"].append(_solid(5, "support", 4.15, (50, 60, 0)))
    units = {"units": [{"idx": [2, 3]}, {"idx": [0, 1]}, {"idx": [5]}]}  # ordre changé
    second = codes.assign(inv, units, previous=first)
    by = {p["code"]: p for p in second["pieces"]}
    assert by["PSV3-P01"]["solids"] == [0, 1] and by["PSV3-P01"]["name"] == "Bras gauche"
    assert by["PSV3-P02"]["solids"] == [2, 3]
    assert "PSV3-P03" in second["retired"]
    assert by["PSV3-P04"]["label"] == "support"  # numéro suivant, P03 n'est jamais réutilisé
    assert second["tests"] == [{"code": "PSV3-T01"}]


def test_manual_submodels_kept():
    first = codes.assign(_inv(), _units())
    first["submodels"] = [{"code": "PSV3-S1", "name": "Cadre", "manual": True, "pieces": ["PSV3-P01", "PSV3-P02"]}]
    second = codes.assign(_inv(), _units(), previous=first)
    assert second["submodels"][0]["pieces"] == ["PSV3-P01", "PSV3-P02"]
    assert {p["code"]: p.get("submodel") for p in second["pieces"]}["PSV3-P01"] == "PSV3-S1"


def test_submodels_from_fusion_paths():
    inv = _inv()
    for s, path in zip(inv["solids"], ["Top/Bras:1", "Top/Bras:1", "Top/Bras:2", "Top/Bras:2", "Modules/Tel:1"]):
        s["path"] = path
    res = codes.assign(inv, _units())
    assert [(s["code"], s["name"], s["pieces"]) for s in res["submodels"]] == [
        ("PSV3-S1", "Top", ["PSV3-P01", "PSV3-P02"]), ("PSV3-S2", "Modules", ["PSV3-P03"])]


def test_same_kind_bodies_get_positions():
    inv = {"slug": "t", "solids": [_solid(0, "longeron", 13.8, (50, 0, 0), 100),
                                   _solid(1, "axe", 1.77, (0, 0, 8)), _solid(2, "axe", 1.77, (100, 0, 8))]}
    res = codes.assign(inv, {"units": [{"idx": [0, 1, 2]}]})
    names = [b["name"] for b in res["pieces"][0]["bodies"]]
    assert names == ["longeron", "axe (gauche)", "axe (droite)"]


if __name__ == "__main__":
    pytest.main([__file__, "-q"])


def test_retouched_piece_keeps_code():
    """Une pièce dont le volume change (retouche) garde son code si son libellé et sa place
    restent ; deux pièces identiques éloignées ne s'échangent pas leurs codes."""
    inv = {"slug": "porteur-escalade", "solids": [
        _solid(0, "maillon", 8.19, (-81, -40, 7)), _solid(1, "maillon", 8.19, (81, -40, 7)),
        _solid(2, "module", 78.3, (-40, -100, 40), size=60)]}
    prev = codes.assign(inv)
    inv2 = {"slug": "porteur-escalade", "solids": [
        _solid(0, "maillon", 4.31, (-81, -42, 5)), _solid(1, "maillon", 4.31, (81, -42, 5)),
        _solid(2, "module", 136.2, (-20, -102, 60), size=60)]}
    res = codes.assign(inv2, previous=prev)
    assert [p["code"] for p in res["pieces"]] == [p["code"] for p in prev["pieces"]]
    assert res["retired"] == []


def test_far_retouched_piece_gets_new_code():
    inv = {"slug": "x-y", "solids": [_solid(0, "module", 10.0, (0, 0, 0))]}
    prev = codes.assign(inv)
    res = codes.assign({"slug": "x-y", "solids": [_solid(0, "module", 12.0, (300, 0, 0))]}, previous=prev)
    assert res["pieces"][0]["code"] != prev["pieces"][0]["code"]


def _write(tmp_path, name, obj):
    import json

    import yaml

    p = tmp_path / name
    p.write_text(json.dumps(obj) if name.endswith(".json") else yaml.safe_dump(obj, allow_unicode=True),
                 encoding="utf-8")
    return p


def test_assign_refuses_mass_retirement(tmp_path, capsys):
    prev = codes.assign(_inv(), _units())
    bare = _inv()
    for s in bare["solids"]:
        s["label"] = f"solide{s['index']}"  # inventaire sans --labels : plus rien ne se reconnaît
    out = tmp_path / "codes.yaml"
    rc = codes.main(["assign", "--inventory", str(_write(tmp_path, "inv.json", bare)),
                     "--previous", str(_write(tmp_path, "prev.yaml", prev)), "--out", str(out)])
    assert rc == 2
    assert not out.exists()
    assert "refusé" in capsys.readouterr().err
    rc = codes.main(["assign", "--inventory", str(_write(tmp_path, "inv.json", bare)),
                     "--previous", str(_write(tmp_path, "prev.yaml", prev)), "--out", str(out),
                     "--force"])
    assert rc == 0 and out.exists()
