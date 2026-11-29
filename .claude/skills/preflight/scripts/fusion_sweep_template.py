"""Balayage cinématique dans Fusion (préflight simulate), à exécuter par le MCP Fusion.

Généré par `sim.py fusion-script sim.yaml` : les marqueurs du modèle sont remplacés. Pour chaque
valeur du paramètre qui pilote le mouvement (ex. « Mouvement angle »), le script recalcule la
conception, puis cherche les interférences entre les corps visibles. Le paramètre retrouve toujours
sa valeur d'origine et rien n'est enregistré. Les faces simplement en contact (pièces collées) ne
comptent pas.

Sortie : une ligne JSON par pas, et le tout dans le fichier OUT (fusion_sweep.json).
"""
import json

import adsk.core
import adsk.fusion

PARAM = "@@PARAM@@"
VALUES = @@VALUES@@
UNIT = "@@UNIT@@"
OUT = r"@@OUT@@"
MIN_MM3 = @@MIN_MM3@@


def run(_context: str):
    app = adsk.core.Application.get()
    design = adsk.fusion.Design.cast(app.activeProduct)
    root = design.rootComponent
    param = design.userParameters.itemByName(PARAM)
    if param is None:
        raise ValueError(f"paramètre {PARAM} introuvable")
    original = param.expression
    steps = []
    try:
        for v in VALUES:
            param.expression = f"{v} {UNIT}"
            adsk.doEvents()
            bodies = adsk.core.ObjectCollection.create()
            names = {}
            for b in root.bRepBodies:
                if b.isVisible:
                    bodies.add(b)
            for occ in root.allOccurrences:
                if not occ.isLightBulbOn:
                    continue
                for b in occ.bRepBodies:
                    if b.isVisible:
                        bodies.add(b)
            for i in range(bodies.count):
                b = bodies.item(i)
                occ = b.assemblyContext
                names[b.entityToken] = f"{occ.name if occ else 'root'}/{b.name}"
            inp = design.createInterferenceInput(bodies)
            inp.areCoincidentFacesIncluded = False
            res = design.analyzeInterference(inp)
            hits = []
            for k in range(res.count):
                r = res.item(k)
                vol = r.interferenceBody.volume * 1000  # cm³ → mm³
                if vol >= MIN_MM3:
                    hits.append({"a": names.get(r.entityOne.entityToken, "?"),
                                 "b": names.get(r.entityTwo.entityToken, "?"),
                                 "volume_mm3": round(vol, 2)})
            step = {"value": v, "unit": UNIT, "interferences": sorted(hits, key=lambda h: -h["volume_mm3"])}
            steps.append(step)
            print(json.dumps(step, ensure_ascii=False))
    finally:
        param.expression = original
        adsk.doEvents()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"parameter": PARAM, "original": original, "steps": steps}, f, ensure_ascii=False, indent=1)
    print("paramètre rétabli :", PARAM, "=", original)
