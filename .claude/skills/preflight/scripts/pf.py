#!/usr/bin/env python3
"""Préflight : moteur déterministe (règles, tri, jeux, marge, parois).

Sortie JSON sur stdout. Dépendance : PyYAML.
Usage : python pf.py <validate|triage|rules|material|clearance|bend|walls> --help
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print(json.dumps({"error": "PyYAML manquant : pip install pyyaml"}), file=sys.stderr)
    sys.exit(2)

SKILL_DIR = Path(__file__).resolve().parent.parent
KB = SKILL_DIR / "kb"
PLACEHOLDER = "[À PRÉCISER]"

ENUMS = {
    "duration": {"permanent", "cyclic", "shock", "short"},
    "fit": {"slide", "press", "snap", "screw", "insert", "print-in-place", "none"},
    "status": {"déduit", "estimée", "validé", "mesurée"},
    "sales_channel": {"etsy", "makerworld", "shop", "none"},
}
FIT_RULES = {"slide": "fit.slide.clearance", "press": "fit.press.clearance", "print-in-place": "fit.pip.clearance"}


# ------------------------------------------------------------------ chargement
def load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def kb_rules() -> list[dict]:
    return load_yaml(KB / "rules.yaml").get("rules", [])


def kb_materials() -> dict:
    return load_yaml(KB / "materials.yaml").get("materials", {})


def kb_regulations() -> list[dict]:
    return load_yaml(KB / "regulations.yaml").get("regulations", [])


def rule(rule_id: str) -> dict | None:
    return next((r for r in kb_rules() if r.get("id") == rule_id), None)


def out(data) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))


def is_unknown(value) -> bool:
    return value is None or value == PLACEHOLDER or (isinstance(value, str) and PLACEHOLDER in value)


def number(value) -> float | None:
    if is_unknown(value) or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ validate
def walk(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, node


def cmd_validate(args) -> int:
    data = load_yaml(Path(args.intent))
    errors, placeholders, unconfirmed = [], [], []
    for key in ("schema_version", "function", "loads", "environment", "interfaces", "success_criteria"):
        if key not in data:
            errors.append(f"champ obligatoire manquant : {key}")
    for i, load in enumerate(data.get("loads") or []):
        d = load.get("duration")
        if not is_unknown(d) and d not in ENUMS["duration"]:
            errors.append(f"loads[{i}].duration invalide : {d} (attendu {sorted(ENUMS['duration'])})")
        if load.get("unit") not in (None, "kg", "N"):
            errors.append(f"loads[{i}].unit invalide : {load.get('unit')}")
    for i, itf in enumerate(data.get("interfaces") or []):
        f = itf.get("fit")
        if not is_unknown(f) and f not in ENUMS["fit"]:
            errors.append(f"interfaces[{i}].fit invalide : {f}")
    ch = data.get("sales_channel")
    if ch is not None and not is_unknown(ch) and ch not in ENUMS["sales_channel"]:
        errors.append(f"sales_channel invalide : {ch}")
    for path, value in walk(data):
        if is_unknown(value) and value is not None:
            placeholders.append(path)
        if path.endswith(".status"):
            if value not in ENUMS["status"]:
                errors.append(f"{path} invalide : {value}")
            elif value in ("déduit", "estimée"):
                unconfirmed.append({"field": path.rsplit(".", 1)[0], "status": value})
    out({"valid": not errors, "errors": errors, "to_clarify": placeholders, "unconfirmed": unconfirmed})
    return 0 if not errors else 1


# ------------------------------------------------------------------ triage
def cmd_triage(args) -> int:
    intent = load_yaml(Path(args.intent))
    atelier = load_yaml(Path(args.atelier)) if args.atelier else {}
    env = intent.get("environment") or {}
    loads = intent.get("loads") or []
    loaded = any(number(l.get("value")) for l in loads)
    durations = {l.get("duration") for l in loads if not is_unknown(l.get("duration"))}
    fits = {i.get("fit") for i in intent.get("interfaces") or [] if not is_unknown(i.get("fit"))}
    tmax = number(env.get("max_temp_c"))
    selling = bool(intent.get("selling")) or intent.get("sales_channel") not in (None, "none", PLACEHOLDER)
    eu = intent.get("eu", atelier.get("eu", True))
    cad_license = (atelier.get("cad") or {}).get("license")

    facts = {
        "food_contact_claimed": bool(env.get("food_contact_claimed")),
        "safety_critical": bool(env.get("safety_critical")),
        "children": bool(env.get("children")),
        "selling": selling,
        "eu": bool(eu),
        "channel": intent.get("sales_channel"),
        "cad_license": cad_license,
        "third_party_model": bool(intent.get("third_party_model")),
        "third_party_license": intent.get("third_party_license"),
    }

    stop, obligations, warnings = [], [], []
    for reg in kb_regulations():
        cond = reg.get("when") or {}
        if all(facts.get(k) == v for k, v in cond.items()):
            item = {"id": reg["id"], "statement": reg["statement"], "sources": reg.get("sources", [])}
            if reg.get("provenance"):
                item["provenance"] = reg["provenance"]
            if reg["kind"] == "stop":
                item["alternative"] = reg.get("alternative")
                stop.append(item)
            elif reg["kind"] == "obligation":
                obligations.append(item)
            else:
                item["severity"] = reg.get("severity", "attention")
                warnings.append(item)

    eliminated, candidates = [], []
    in_stock = {f.get("material") for f in atelier.get("filaments_in_stock") or []}
    for name, mat in kb_materials().items():
        limit_key = "softening_under_load_c" if loaded else "failure_under_load_c"
        limit = mat.get(limit_key)
        entry = {"material": name, "in_stock": name in in_stock if in_stock else None}
        if tmax is not None and limit is not None and limit <= tmax:
            entry.update(reason=f"{limit_key} = {limit} °C ≤ température max d'usage {tmax:g} °C",
                         rule="env.temp.material-limit")
            eliminated.append(entry)
            continue
        notes = list(mat.get("notes") or [])
        if limit is None:
            notes.insert(0, "Température sous charge non sourcée : fournir la fiche technique.")
        entry["notes"] = notes
        candidates.append(entry)

    if in_stock and candidates and not any(c["in_stock"] for c in candidates):
        warnings.append({"id": "atelier.stock", "severity": "attention",
                         "statement": "Aucun matériau candidat n'est en stock : "
                                      + ", ".join(c["material"] for c in candidates) + " à acheter."})
    if not candidates:
        warnings.append({"id": "env.temp.material-limit", "severity": "échec",
                         "statement": "Aucun matériau de la base ne tient la température d'usage : autre procédé ou matériau "
                                      "avec fiche technique à fournir."})
    if tmax is None:
        warnings.append({"id": "env.temp.material-limit", "severity": "attention",
                         "statement": "Température max d'usage inconnue : aucun matériau n'a pu être éliminé."})
    if loaded:
        warnings.append(_rule_warning("str.anisotropy.hook", "attention"))
    if "permanent" in durations:
        warnings.append(_rule_warning("str.creep.datasheets", "attention"))
    if "cyclic" in durations:
        warnings.append(_rule_warning("str.fatigue.pla", "attention"))
    if "snap" in fits:
        warnings.append(_rule_warning("fit.snap.strain", "info"))
        warnings.append(_rule_warning("fit.snap.pla", "attention"))
    if env.get("outdoor") or env.get("uv"):
        warnings.append(_rule_warning("env.outdoor.petg", "attention"))
    if env.get("humidity"):
        warnings.append(_rule_warning("env.humidity.nylon", "info"))
    if fits & {"slide", "press", "snap", "print-in-place"}:
        warnings.append(_rule_warning("fit.measure-first", "info"))

    risk_class = "arrêt" if stop else ("élevé" if (loaded and ("permanent" in durations or facts["children"])) else
                                       ("moyen" if loaded or selling else "faible"))
    out({"risk_class": risk_class, "stop": stop, "eliminated_materials": eliminated,
         "candidate_materials": candidates, "warnings": [w for w in warnings if w],
         "obligations": obligations, "facts": facts})
    return 0


def _rule_warning(rule_id: str, severity: str) -> dict | None:
    r = rule(rule_id)
    if not r:
        return None
    return {"id": rule_id, "severity": severity, "statement": r["statement"],
            "confidence": r.get("confidence"), "sources": r.get("sources", [])}


# ------------------------------------------------------------------ rules / material
def cmd_rules(args) -> int:
    rules = kb_rules()
    if args.id:
        rules = [r for r in rules if r.get("id") == args.id]
    if args.tag:
        rules = [r for r in rules if args.tag in (r.get("tags") or [])]
    out(rules)
    return 0 if rules else 1


def cmd_material(args) -> int:
    mats = kb_materials()
    key = next((k for k in mats if k.lower() == args.name.lower()), None)
    if not key:
        out({"error": f"matériau inconnu : {args.name}", "known": sorted(mats)})
        return 1
    out({"material": key, **mats[key]})
    return 0


# ------------------------------------------------------------------ clearance
def _calibrations(atelier_path: str | None) -> list[dict]:
    if not atelier_path:
        return []
    atelier = load_yaml(Path(atelier_path))
    cals = list(atelier.get("calibrations") or [])
    extra = Path(atelier_path).with_name("calibration.yaml")
    if extra.exists():
        cals += load_yaml(extra).get("calibrations") or []
    return cals


def cmd_clearance(args) -> int:
    matches = [c for c in _calibrations(args.atelier)
               if c.get("fit") == args.fit and not c.get("superseded_by")
               and (args.printer is None or c.get("printer") == args.printer)
               and (args.material is None or str(c.get("material", "")).lower() == args.material.lower())
               and (args.orientation is None or c.get("orientation") == args.orientation)]
    if matches:
        best = sorted(matches, key=lambda c: str(c.get("measured_at", "")))[-1]
        out({"fit": args.fit, "per_side_mm": best.get("value_mm"), "provenance": "measured",
             "confidence": "high", "calibration": best})
        return 0
    rule_id = FIT_RULES.get(args.fit)
    r = rule(rule_id) if rule_id else None
    if not r:
        out({"fit": args.fit, "per_side_mm": None, "provenance": None,
             "message": f"Aucune règle de jeu pour « {args.fit} » : {PLACEHOLDER}"})
        return 1
    value = r.get("value") or {}
    out({"fit": args.fit, "per_side_mm": value.get("default"), "range_mm": value.get("per_side_mm"),
         "provenance": "rule", "rule": rule_id, "confidence": r.get("confidence"),
         "contradictions": r.get("contradictions"), "fix": r.get("fix"),
         "note": "Valeur générique : la calibrer sur l'imprimante et le filament (/preflight test calibration)."})
    return 0


# ------------------------------------------------------------------ bend
def cmd_bend(args) -> int:
    """Poutre console à section rectangulaire, charge au bout : sigma = 6 F L / (b h^2)."""
    for name in ("force_n", "length_mm", "width_mm", "height_mm", "strength_mpa"):
        if getattr(args, name) <= 0:
            out({"error": f"{name} doit être > 0"})
            return 1
    sigma = 6 * args.force_n * args.length_mm / (args.width_mm * args.height_mm ** 2)
    factor, factor_src = 1.0, "aucun coefficient"
    if args.duration:
        policy = {}
        if args.atelier:
            policy = (load_yaml(Path(args.atelier)).get("safety_policy") or {})
        if not policy:
            policy = (load_yaml(SKILL_DIR / "templates" / "atelier.yaml").get("safety_policy") or {})
        factor = float((policy.get("factor_by_duration") or {}).get(args.duration, 1.0))
        factor_src = f"politique de l'atelier ({policy.get('provenance', 'policy')}), durée {args.duration}"
    margin = args.strength_mpa / (sigma * factor)
    out({"model": "console rectangulaire, charge au bout : σ = 6·F·L / (b·h²)",
         "stress_mpa": round(sigma, 2), "strength_mpa": args.strength_mpa,
         "safety_factor": factor, "safety_factor_source": factor_src,
         "margin": round(margin, 2), "ok": margin >= 1.0,
         "warning": "Indication, pas certification. Résistance de la direction réellement sollicitée (Z si la charge "
                    "sépare les couches). Fluage non pris en compte : essai physique obligatoire (str.creep.datasheets)."})
    return 0


# ------------------------------------------------------------------ walls
def cmd_walls(args) -> int:
    r = rule("dfam.wall.extrusion-multiple")
    factor = (r.get("value") or {}).get("line_width_factor", 1.125)
    line = args.nozzle * factor
    out({"nozzle_mm": args.nozzle, "line_width_mm": round(line, 3),
         "walls_mm": [round(line * n, 2) for n in range(1, 7)],
         "avoid": f"entre {round(line, 2)} et {round(2 * line, 2)} mm", "rule": "dfam.wall.extrusion-multiple"})
    return 0


# ------------------------------------------------------------------ main
def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="pf.py", description="Moteur déterministe Préflight")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("validate"); s.add_argument("intent"); s.set_defaults(fn=cmd_validate)
    s = sub.add_parser("triage"); s.add_argument("intent"); s.add_argument("--atelier"); s.set_defaults(fn=cmd_triage)
    s = sub.add_parser("rules"); s.add_argument("--tag"); s.add_argument("--id"); s.set_defaults(fn=cmd_rules)
    s = sub.add_parser("material"); s.add_argument("name"); s.set_defaults(fn=cmd_material)
    s = sub.add_parser("clearance")
    s.add_argument("--fit", required=True, choices=sorted(ENUMS["fit"]))
    s.add_argument("--printer"); s.add_argument("--material"); s.add_argument("--orientation"); s.add_argument("--atelier")
    s.set_defaults(fn=cmd_clearance)
    s = sub.add_parser("bend")
    for name in ("--force-n", "--length-mm", "--width-mm", "--height-mm", "--strength-mpa"):
        s.add_argument(name, type=float, required=True)
    s.add_argument("--duration", choices=sorted(ENUMS["duration"])); s.add_argument("--atelier")
    s.set_defaults(fn=cmd_bend)
    s = sub.add_parser("walls"); s.add_argument("--nozzle", type=float, default=0.4); s.set_defaults(fn=cmd_walls)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
