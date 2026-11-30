"""Résumé lisible de out/results.json (sim.py)."""
import json
import sys
from pathlib import Path

r = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else "out/results.json").read_text(encoding="utf-8"))
print("contrôle", r["check"]["weight_n"], "N ; pénétration", r["check"]["initial_penetration_mm"][:3])
for n, e in r["scenarios"].items():
    if "error" in e:
        print(n, "ERREUR", e["error"])
        continue
    lost = [k for k, v in e.get("payloads", {}).items() if v["lost"]]
    drift = max([v["drift_mm"] for v in e.get("payloads", {}).values()] or [0])
    print(f"\n== {n} : bascule max {e['tilt_max_deg']}°, charges perdues {lost}, dérive max {drift} mm")
    print("  soudures :", list(e.get("weld_peak_n", {}).items())[:5])
    print("  contacts :", list(e["contact_peak_n"].items())[:5])
    for k, v in (e.get("sliders") or {}).items():
        print("  ", k, v)
