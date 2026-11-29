# /preflight sketch — croquis 2D coté, à valider avant toute 3D

But : montrer la pièce **à plat, cotée**, avant d'investir dans une image produit ou un modèle 3D.
C'est le moment le moins cher pour corriger une proportion, une interface oubliée ou une cote
mal comprise. Aucune étape suivante (`concept` ou `design`) ne démarre tant que le croquis n'est
pas **validé par l'utilisateur**.

## Prérequis

- `plan.md` et `params.yaml` existent (sinon : `plan`).
- build123d-mcp connecté (serveur `build123d-mcp` du projet, version figée 0.3.91), ou build123d
  en local (`uv run --python 3.12 --with "build123d>=0.13,<0.14" python <script>`).

## Pourquoi cette étape échoue (banc du 2026-11-27)

Sur des profils bien cotés, build123d + LLM est exact (16/16). Ce qui casse, c'est le **concept** :
exigences implicites non déduites (un objet porté tombe), enveloppes d'objets absentes, rebord de 40 mm
pour un sac de 160 mm, poignée loin du centre de gravité, fonctions laissées en « ? ». Avec les critères
ci-dessous et la boucle `check_sketch.py`, ces échecs passent de 8–10 à 0 sur les cas de test.
Critères sourcés : [`kb/sketch-criteria.md`](../kb/sketch-criteria.md) (partie B pour le concept).

## Étapes

0. **Exigences implicites, avant de dessiner.** Écris `work/<slug>/sketch/sketch_reqs.yaml` à partir de
   `intent.yaml` : `bed_mm`, les **objets** transportés ou tenus (forme, cotes, masse, nombre), les
   **exigences** explicites (`R1…`, avec `object:` ou `kind: handle | fold | extension | access | stability`)
   et les **implicites** que l'usage impose sans que l'utilisateur les dise (`I1…`) :
   - `retention` (`min_ratio` : 0,5 pour un objet porté ou balancé, 0,3 pour un objet posé) ;
   - `balance` (`max_offset_ratio: 0.1`) si on porte le produit par une poignée ;
   - `bed`, `interference` ; une `stability` si un effort d'usage pousse le produit (doigt sur un écran).
   Montre cette liste à l'utilisateur en même temps que le croquis.
1. **Choisir les vues** utiles à cette pièce, pas plus : en général une vue de face et une vue de
   dessus ; une vue de côté ou une coupe seulement si une interface (emboîtement, vis, clip) ou la
   zone critique de `plan.md` ne se lit pas autrement.
2. **Écrire le script** `modeling/design/<slug>/<slug>_sketch.py` :
   - toutes les cotes lues depuis `params.yaml` (aucune constante dans le script) ;
   - contours 2D en build123d (`BuildSketch`), une vue par plan ;
   - cotes hors-tout + cotes des interfaces et de la zone critique, avec
     `from build123d import Draft` et `from build123d_drafting import Dimension` ; une cote `[À PRÉCISER]` dans `params.yaml` est
     dessinée en pointillé et étiquetée `?` ;
   - indiquer la **direction de la charge** (flèche) et le **sens d'impression** (axe Z) retenus
     par `plan.md` ;
   - export `modeling/design/<slug>/<slug>_sketch.svg` (ExportSVG) et `.dxf` (ExportDXF) ;
   - **enveloppes des objets** dessinées à leur place d'usage (trait mixte), avec le jeu d'insertion ;
   - vues de face et de côté **en coupe** au plan médian des objets (une paroi qui entoure un objet
     apparaît à côté de lui, pas devant) ;
   - **état replié** dessiné si l'intention parle de plier ou ranger : mêmes pièces, mouvement rigide
     autour d'articulations nommées, encombrement coté ;
   - et, au niveau module, la sortie structurée lue par le contrôle :
     ```python
     VIEWS = {"face": {"axes": ("X", "Z"), "parts": {nom: Sketch}, "objects": {nom: Sketch}},
              "dessus": {"axes": ("X", "Y"), ...}, "cote": {"axes": ("Y", "Z"), ...}}
     FOLDED = None            # ou même forme pour l'état replié
     SERVES = {"R1": ["piece", ...], "I1": [...]}   # pièce(s) qui réalisent chaque exigence
     HANDLE = "piece" or None
     OPEN_ITEMS = ["hypothèse ou cote encore ouverte", ...]
     JOINTS = {   # articulations et glissières, coordonnées monde (mm, degrés) ; lues par `animate`
       "charniere_anse": {"kind": "hinge", "parts": ["anse"], "point": (x, y, z), "axis": (0, 1, 0), "range": (0, 90)},
       "rail_module":    {"kind": "slide", "parts": ["pod_ecouteurs"], "direction": (1, 0, 0), "travel": 40},
     }
     ```
     Mêmes coordonnées monde dans toutes les vues ; noms d'objets = ceux de `sketch_reqs.yaml`
     (`stylo_1`, `stylo_2`… pour les objets en plusieurs exemplaires).
   - Aucune exigence obligatoire en `?` : prends une valeur par défaut justifiée et liste-la dans
     `OPEN_ITEMS`. Le `?` reste réservé aux cotes `[À PRÉCISER]` de `params.yaml`.
3. **Exécuter et contrôler** via build123d-mcp : `execute_file`, puis `lint_drawing` sur le SVG
   (cotes qui ne correspondent pas à la géométrie, chevauchements), puis `render_drawing` pour
   obtenir le PNG à montrer. Corrige jusqu'à ce que `lint_drawing` ne signale plus rien de bloquant.
   (Ces outils de dessin sont marqués « déplacés vers draftwright » à partir de la 0.4 : garde la
   version figée, ou bascule vers draftwright lors d'une montée de version.)
   **Deux pièges connus (0.3.91, 2026-11-29)** :
   - `lint_drawing` a un budget de 10 s ; l'import à froid de build123d prend environ 12 s sous
     Windows, le processus est tué et l'outil répond seulement « Error executing tool ». Préchauffe
     d'abord : `execute("from build123d import *\nimport build123d_drafting")`, puis relance.
   - Un script qui lit `params.yaml` ne passe pas dans `execute_file` (imports `pathlib`/`yaml`
     bloqués) : on l'exécute en local, et `lint_drawing(svg_path=…)` ne contrôle alors que le SVG
     (texte natif). Le contrôle des cotes et étiquettes (label ≠ mesure, étiquette sur un trait,
     chevauchements, traits redondants) se fait **dans le script** avec les mêmes fonctions :
     ```python
     from build123d_drafting import lint_drawing, find_interferences   # sous warnings DeprecationWarning ignorés
     OBST = []  # boîtes des segments du dessin ; une courbe est découpée (sa boîte entière masquerait tout)
     for e in solid:
         pts = [e.position_at(t / 24) for t in range(25)]
         OBST += [(min(a.X, b.X), min(a.Y, b.Y), max(a.X, b.X), max(a.Y, b.Y)) for a, b in zip(pts, pts[1:])]
     LINT = list(lint_drawing(dims)) + list(find_interferences(dims + notes, obstacles=OBST))
     ```
     Corrige jusqu'à `LINT` vide. Une étiquette de texte apparaît comme `"?"` dans les messages :
     retrouve-la en lançant `find_interferences([note], obstacles=OBST)` note par note.
   Puis le **contrôle de concept**, jusqu'à `n_fail == 0` **avant** de montrer le croquis :
   ```
   python scripts/check_sketch.py --reqs work/<slug>/sketch/sketch_reqs.yaml <slug>_sketch.py --png work/<slug>/sketch/<slug>_check.png
   ```
   (avec build123d, pyyaml et matplotlib : `uv run --python 3.12 --with "build123d>=0.13,<0.14" --with pyyaml --with matplotlib python ...`).
   Il vérifie : K1 chaque exigence servie par une pièce et chaque objet dessiné ; K2 aucune pièce ne
   traverse un objet ; K3 rétention des deux côtés ≥ `min_ratio` ; K4 même étendue sur un axe dans
   toutes les vues ; K5 pièces ≤ plateau ; K6 poignée à l'aplomb du CdG chargé ; K7 points ouverts ;
   K8 état replié. Regarde aussi le PNG : le contrôle ne juge ni l'ergonomie ni la logique du concept.
4. **Faire valider** : montre le PNG et liste, en face, les exigences implicites retenues (étape 0),
   le résultat du contrôle, les hypothèses de `OPEN_ITEMS`, les cotes `estimée` / `[À PRÉCISER]` et
   les choix de `plan.md` qu'il matérialise. Demande explicitement :
   > Le croquis est-il bon ? (oui / corrections)
   Applique les corrections dans `params.yaml` (jamais seulement dans le script), puis recommence
   l'étape 3. Chaque correction acceptée change le plan : signale-la, et si elle touche une règle
   (épaisseur, jeu, marge), relance le calcul de `plan` concerné.
5. **Après validation**, demande la suite :
   > On passe à une **image produit** (`concept` : aperçu stylé pour le marché, payant), à une
   > **animation d'usage** (`animate` : poser, porter, plier, étendre ; environ une heure, facultatif) ou
   > **directement à la modélisation 3D** (`design`) ?

## Enregistrement

- Mode local : `work/<slug>/sketch/` (PNG + lien vers le SVG/DXF) et une ligne « croquis validé le
  … » dans `plan.md`.
- Mode Batchivo : rattache le PNG à l'idée (`upload_idea_image` puis `add_idea_entry` avec la note
  « croquis 2D validé ») ou au modèle ; `update_design_brief(steps={"sketch": "done"})` seulement
  après la validation ; `in_progress` tant qu'elle n'est pas donnée. Si l'utilisateur choisit
  d'aller directement à `design`, marque `concept` à `skipped`.

## Sortie

Chemin du PNG, du SVG et du DXF, cotes encore ouvertes, statut de validation, prochaine commande
(`concept` ou `design`, au choix de l'utilisateur).
