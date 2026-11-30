"""Rangement en diagonale des pièces plus longues que le plateau (/preflight slice).

Une pièce L × W posée parallèlement à la diagonale d'un plateau carré de côté S tient si son bord
le plus éloigné de la diagonale est à une distance b telle que la corde du carré à cette distance
est au moins L : corde(b) = S·√2 − 2·b, donc b ≤ (S·√2 − L) / 2. Une pièce courte peut donc aller
loin de la diagonale (dans les coins), une pièce longue doit rester près d'elle.

Les pièces sont rangées en bandes parallèles à la diagonale : une bande a la largeur de sa pièce la
plus large et reçoit des pièces bout à bout (longueur = somme des longueurs + écarts). Les bandes
sont empilées ; on cherche le décalage de la pile qui respecte la limite de chaque bande
(la plus contrainte au milieu). Remplissage « premier qui tient », pièces de la plus longue à la
plus courte.

Usage en bibliothèque :
    plates = pack([{"id": "P01", "L": 332, "W": 21.8}, ...], side=254, gap=6)
    poses = place(plates[0], side=254, gap=6, offset=1)  # id → (x, y, angle_deg) du centre
"""

from __future__ import annotations

import math


def limit(length: float, side: float) -> float:
    """Distance maximale à la diagonale du bord extérieur d'une bande de cette longueur."""
    return (side * math.sqrt(2) - length) / 2


def strip_len(strip: dict, gap: float) -> float:
    return sum(p["L"] for p in strip["parts"]) + gap * (len(strip["parts"]) - 1)


def arrange(strips: list[dict], side: float, gap: float):
    """Ordre des bandes et position de chacune (bord bas, distance signée à la diagonale), ou None.
    Les bandes les plus contraintes au milieu, les autres alternées de part et d'autre."""
    if not strips:
        return []
    order = sorted(strips, key=lambda s: limit(strip_len(s, gap), side))
    stack: list[dict] = []
    for i, s in enumerate(order):
        if i % 2:
            stack.append(s)
        else:
            stack.insert(0, s)
    pos, y = [], 0.0
    for s in stack:
        pos.append(y)
        y += s["W"] + gap
    lo, hi = -math.inf, math.inf
    for s, p in zip(stack, pos):
        b = limit(strip_len(s, gap), side)
        if s["W"] > 2 * b:
            return None
        lo, hi = max(lo, -b - p), min(hi, b - p - s["W"])
    if lo > hi + 1e-9:
        return None
    shift = (lo + hi) / 2
    return [(s, p + shift) for s, p in zip(stack, pos)]


def _try(plate: list[dict], part: dict, side: float, gap: float):
    """Plateau avec la pièce ajoutée (dans une bande existante ou une nouvelle), ou None."""
    for i, s in enumerate(plate):
        cand = [dict(x, parts=list(x["parts"])) for x in plate]
        cand[i]["parts"].append(part)
        cand[i]["W"] = max(cand[i]["W"], part["W"])
        if arrange(cand, side, gap) is not None:
            return cand
    cand = [dict(x, parts=list(x["parts"])) for x in plate] + [{"W": part["W"], "parts": [part]}]
    return cand if arrange(cand, side, gap) is not None else None


def pack(parts: list[dict], side: float, gap: float, plates: list | None = None) -> list[list[dict]]:
    """Range les pièces ({id, L, W}) dans le moins de plateaux possible (premier qui tient).
    Une pièce qui ne tient seule sur aucun plateau lève ValueError."""
    plates = [list(p) for p in (plates or [])]
    for part in sorted(parts, key=lambda p: (-p["L"], -p["W"])):
        for k, pl in enumerate(plates):
            c = _try(pl, part, side, gap)
            if c is not None:
                plates[k] = c
                break
        else:
            c = _try([], part, side, gap)
            if c is None:
                raise ValueError(f"{part['id']} ne tient pas en diagonale ({part['L']} × {part['W']} mm)")
            plates.append(c)
    return plates


def fits_all(plates: list[list[dict]], parts: list[dict], side: float, gap: float):
    """Les plateaux avec toutes ces pièces ajoutées sans nouveau plateau, ou None."""
    out = [list(p) for p in plates]
    for part in sorted(parts, key=lambda p: (-p["L"], -p["W"])):
        for k, pl in enumerate(out):
            c = _try(pl, part, side, gap)
            if c is not None:
                out[k] = c
                break
        else:
            return None
    return out


def place(plate: list[dict], side: float, gap: float, offset: float = 0.0) -> dict:
    """Centre (x, y) et angle (45°) de chaque pièce, dans le repère du plateau ; `offset` décale
    le carré utile depuis l'origine (marge au bord)."""
    arr = arrange(plate, side, gap)
    if arr is None:
        raise ValueError("plateau infaisable")
    c = offset + side / 2
    t = (1 / math.sqrt(2), 1 / math.sqrt(2))      # le long de la diagonale
    n = (-1 / math.sqrt(2), 1 / math.sqrt(2))     # vers le coin haut gauche
    out = {}
    for s, lo in arr:
        v = lo + s["W"] / 2
        u = -strip_len(s, gap) / 2
        for p in s["parts"]:
            uc = u + p["L"] / 2
            out[p["id"]] = (c + uc * t[0] + v * n[0], c + uc * t[1] + v * n[1], 45.0)
            u += p["L"] + gap
    return out
