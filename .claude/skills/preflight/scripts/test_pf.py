"""Tests du moteur Préflight : python -m unittest discover -s scripts (depuis le dossier du skill)."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import yaml

import pf

INTENT = {
    "schema_version": 1,
    "function": "Crochet porte-sac sur tige d'appuie-tête",
    "loads": [{"value": 5, "unit": "kg", "direction": "bas", "duration": "permanent", "status": "validé"}],
    "environment": {"max_temp_c": 80, "food_contact_claimed": False, "children": False,
                    "safety_critical": False, "status": "validé"},
    "interfaces": [{"neighbour": "tige", "fit": "snap", "status": "estimée"}],
    "selling": True, "sales_channel": "etsy", "eu": True,
    "success_criteria": ["tient 5 kg"],
}


def run(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = pf.main(argv)
    return rc, json.loads(buf.getvalue())


class PfTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.intent = self.dir / "intent.yaml"
        self.atelier = self.dir / "atelier.yaml"
        self.write(self.intent, INTENT)
        atelier = yaml.safe_load((pf.SKILL_DIR / "templates" / "atelier.yaml").read_text(encoding="utf-8"))
        atelier["filaments_in_stock"] = [{"material": "PLA"}, {"material": "PETG"}]
        atelier["cad"]["license"] = "fusion-personal"
        self.write(self.atelier, atelier)

    def write(self, path, data):
        path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

    def test_knowledge_base_rules_all_have_sources(self):
        for r in pf.kb_rules():
            self.assertTrue(r.get("sources"), f"{r['id']} sans source")
        ids = [r["id"] for r in pf.kb_rules()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_validate_reports_unconfirmed_and_bad_enum(self):
        rc, res = run(["validate", str(self.intent)])
        self.assertEqual(rc, 0)
        self.assertIn({"field": "interfaces[0]", "status": "estimée"}, res["unconfirmed"])
        bad = dict(INTENT, loads=[dict(INTENT["loads"][0], duration="forever")])
        self.write(self.intent, bad)
        rc, res = run(["validate", str(self.intent)])
        self.assertEqual(rc, 1)

    def test_triage_car_hook(self):
        rc, res = run(["triage", str(self.intent), "--atelier", str(self.atelier)])
        eliminated = {e["material"] for e in res["eliminated_materials"]}
        self.assertEqual(eliminated, {"PLA", "PETG"})
        warn_ids = {w["id"] for w in res["warnings"]}
        self.assertTrue({"str.creep.datasheets", "reg.cad.fusion-personal", "atelier.stock"} <= warn_ids)
        self.assertEqual({o["id"] for o in res["obligations"]},
                         {"reg.eu.gpsr", "reg.eu.pld-2024-2853", "reg.etsy.original-design"})
        self.assertEqual(res["stop"], [])

    def test_triage_food_claim_stops(self):
        self.write(self.intent, dict(INTENT, environment=dict(INTENT["environment"], food_contact_claimed=True)))
        _, res = run(["triage", str(self.intent)])
        self.assertEqual(res["risk_class"], "arrêt")
        self.assertEqual([s["id"] for s in res["stop"]], ["reg.food.claim"])

    def test_triage_unknown_temperature_eliminates_nothing(self):
        self.write(self.intent, dict(INTENT, environment=dict(INTENT["environment"], max_temp_c=pf.PLACEHOLDER)))
        _, res = run(["triage", str(self.intent)])
        self.assertEqual(res["eliminated_materials"], [])

    def test_clearance_prefers_latest_calibration(self):
        atelier = yaml.safe_load(self.atelier.read_text(encoding="utf-8"))
        atelier["calibrations"] = [
            {"fit": "slide", "material": "PETG", "value_mm": 0.25, "measured_at": "2026-10-01"},
            {"fit": "slide", "material": "PETG", "value_mm": 0.18, "measured_at": "2026-11-20"},
        ]
        self.write(self.atelier, atelier)
        _, res = run(["clearance", "--fit", "slide", "--material", "petg", "--atelier", str(self.atelier)])
        self.assertEqual((res["per_side_mm"], res["provenance"]), (0.18, "measured"))
        _, res = run(["clearance", "--fit", "slide"])
        self.assertEqual((res["per_side_mm"], res["provenance"]), (0.20, "rule"))

    def test_bend(self):
        _, res = run(["bend", "--force-n", "49", "--length-mm", "30", "--width-mm", "10",
                      "--height-mm", "8", "--strength-mpa", "42.8", "--duration", "permanent"])
        self.assertAlmostEqual(res["stress_mpa"], 13.78, places=2)
        self.assertEqual(res["safety_factor"], 4.0)
        self.assertFalse(res["ok"])

    def test_walls(self):
        _, res = run(["walls", "--nozzle", "0.4"])
        self.assertEqual(res["walls_mm"][:4], [0.45, 0.9, 1.35, 1.8])


if __name__ == "__main__":
    unittest.main()
