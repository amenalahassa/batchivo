"""Profils Bambu Studio aplatis pour la ligne de commande (/preflight slice).

La CLI applique mal les profils hérités : on résout la chaîne `inherits` et on écrit un JSON
complet. Depuis Bambu Studio 2.x, les G-codes d'une imprimante (démarrage, fin, changement de
couche, de filament, timelapse) sont dans des fichiers à part nommés
« <imprimante> template <clé> » ; sans eux, le profil garde le G-code générique de
`fdm_machine_common` (pas de mise à niveau ni de purge propres à la machine).

Usage en bibliothèque :
    idx = load_index([system_dir, user_dir])
    machine = flatten(idx, "Bambu Lab A1 0.4 nozzle")
    check_machine(machine, "A1")   # lève une erreur si le G-code de démarrage est générique
"""

from __future__ import annotations

import json
import os
from pathlib import Path

TEMPLATE = " template "


def default_roots() -> list[Path]:
    """Profils système à jour puis profils de l'utilisateur (Windows : %APPDATA%)."""
    app = Path(os.environ.get("APPDATA", "")) / "BambuStudio"
    roots = [app / "system" / "BBL"]
    roots += sorted((app / "user").glob("[0-9]*")) if (app / "user").exists() else []
    return [r for r in roots if r.exists()]


def load_index(roots) -> dict[str, dict]:
    """Nom → profil, les derniers dossiers l'emportent (utilisateur après système)."""
    idx: dict[str, dict] = {}
    for root in roots:
        for f in sorted(Path(root).rglob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if isinstance(d, dict) and isinstance(d.get("name"), str):
                idx[d["name"]] = d
    return idx


def chain(idx: dict[str, dict], name: str) -> list[str]:
    """Noms de la racine jusqu'au profil demandé."""
    out, seen = [], set()
    while name:
        if name in seen:
            raise ValueError(f"héritage circulaire : {name}")
        if name not in idx:
            raise KeyError(f"profil introuvable : {name}")
        seen.add(name)
        out.append(name)
        name = idx[name].get("inherits") or None
    return out[::-1]


def templates(idx: dict[str, dict], name: str) -> dict:
    """Clés apportées par les fichiers « <name> template <clé> »."""
    out = {}
    for n, d in idx.items():
        if n.startswith(name + TEMPLATE):
            out.update({k: v for k, v in d.items() if k not in ("name", "instantiation", "inherits")})
    return out


def flatten(idx: dict[str, dict], name: str) -> dict:
    merged: dict = {}
    for n in chain(idx, name):
        merged.update({k: v for k, v in idx[n].items() if k != "inherits"})
        merged.update(templates(idx, n))
    merged["name"] = name
    merged.pop("instantiation", None)
    return merged


def check_machine(machine: dict, model: str) -> None:
    """Le G-code de démarrage doit être celui de la machine (« ;===== machine: A1 »)."""
    g = machine.get("machine_start_gcode", "")
    if f"machine: {model}" not in g:
        raise ValueError(f"G-code de démarrage générique : le modèle « {model} » n'y est pas "
                         "(fichiers « template » non appliqués ?)")
