# /preflight sketch — croquis 2D coté, à valider avant toute 3D

But : montrer la pièce **à plat, cotée**, avant d'investir dans un modèle 3D ou une image.
C'est le moment le moins cher pour corriger une proportion, une interface oubliée, une cote
mal comprise ou une pièce qui ne pourra pas se monter. Aucune étape suivante (`design`) ne
démarre tant que le croquis n'est pas **validé par l'utilisateur**. Les images produit
(`concept`) viennent bien plus tard, après `check`, `simulate` et `slice` (règle 9 de `SKILL.md`).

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

**Étape préalable — comprendre ce que veut l'utilisateur, avant de dessiner.** Un croquis main,
une photo d'inspiration ou une consigne courte laissent toujours plusieurs lectures. Retour
d'expérience (porteur-escalade, 2026-11-29) : chaque réponse a changé la géométrie, et ce qui
n'avait pas été demandé a dû être refait.

- **Décris d'abord ta lecture** de chaque vue ou image, en une phrase par élément (« je lis :
  sac dans le haut, accessible par le trou rond… »), puis pose les questions avec
  `AskUserQuestion` (au plus 4 par tour, 2 à 4 options exclusives, ta recommandation en premier,
  l'option « Autre » reste libre). Une question tient seule : elle cite l'élément du croquis
  dont elle parle.
- **Ce qu'il faut toujours lever** quand rien ne le fixe : rôle de chaque élément dessiné (un
  cercle à un coin : nœud, pivot, pied ?) ; où va chaque objet (dans la pièce, dans un module, sur
  quelle face) ; comment ça plie (quel axe, quelle pièce reste rigide, dans quel ordre) ; de quoi
  sont faites les parois (pleines, tissu, cadre ouvert) ; comment on porte (anse, sangle,
  mousqueton) ; quelles tailles d'objets (pire cas de l'intention ou objets de l'utilisateur, si
  un autre modèle à lui en donne d'autres) ; quel type de liaison (vis, axe clipsé…).
- **Annonce la conséquence chiffrée** dans la question quand un choix change l'encombrement
  (« la gourde debout dedans : cube d'environ 400 mm de haut ; dehors : 160 × 160 × 250 »).
- Si une réponse combine deux options ou contredit une autre, **repose une question ciblée**
  plutôt que de trancher seul. Une image de référence (« même système que l'image 2 ») se décrit
  en retour : ce que tu en reprends (pièce rigide en U, bras à genou qui s'y range) et ce que tu
  n'en reprends pas.
- Ce que tu décides seul (une valeur par défaut, un mécanisme imposé par la géométrie) va dans
  `OPEN_ITEMS` et dans le message de validation, jamais en silence. Quand une demande de
  l'utilisateur fait échouer un contrôle, explique pourquoi et laisse-le choisir (ex. : ajouter des
  joues ou accepter un maintien au-dessus du centre de gravité).
- À chaque retour sur un croquis montré, recommence ici : relis ce qui est demandé, demande ce
  qui reste ambigu, puis redessine.

0. **Exigences implicites, avant de dessiner.** Écris `work/<slug>/sketch/sketch_reqs.yaml` à partir de
   `intent.yaml` : `bed_mm`, les **objets** transportés ou tenus (forme, cotes, masse, nombre), les
   **exigences** explicites (`R1…`, avec `object:` ou `kind: handle | fold | extension | access | stability`)
   et les **implicites** que l'usage impose sans que l'utilisateur les dise (`I1…`) :
   - `retention` (`min_ratio` : 0,5 pour un objet porté ou balancé, 0,3 pour un objet posé) ;
   - `balance` (`max_offset_ratio: 0.1`) si on porte le produit par une poignée ;
   - `bed`, `interference` ; une `stability` si un effort d'usage pousse le produit (doigt sur un écran).
   Montre cette liste à l'utilisateur en même temps que le croquis.

   **Découpage en pièces et montage** ([`kb/assembly.md`](../kb/assembly.md)), dans le même
   fichier, sous `parts:` : pour chaque pièce, `print_face` (face posée), `order` (place dans le
   montage, objets portés compris), `gesture` (le geste qui l'enlève : soulever de x mm, glisser,
   incliner, clipser) et `hardware` (vis, écrous qui se trouvent sur le chemin). Relis les règles
   d'accroche : jamais deux crochets face à face, un crochet plus bas que sa fente, une pièce
   amovible qui s'enlève sans retourner le produit. Pour chaque accroche (crochet, clip,
   baïonnette), dessine une **coupe de montage** : la pièce en place, puis au milieu de son geste.
   Un geste qui ne passe pas sur cette coupe se corrige ici, avant toute 3D.
1. **Choisir les vues** utiles à cette pièce : une vue de face et une vue de dessus au minimum ; une
   vue de côté ou une coupe si une interface (emboîtement, vis, clip) ou la zone critique de
   `plan.md` ne se lit pas autrement. Pour un assemblage ou un mécanisme, applique en plus le
   **niveau de détail** ci-dessous : un croquis qui laisse deviner quelque chose sera mal compris.

   **Niveau de détail attendu (ne rien laisser sous-entendu)** — référence : croquis v4 du
   porteur-escalade (`modeling/design/porteur-escalade/porteur-escalade_sketch_v4.py`).
   - **Vraies formes, pas des rectangles.** Décris chaque pièce par des blocs (contour XY, z bas,
     z haut) ; la même description donne les solides 3D (extrusion, fentes et trous percés) et les
     coupes 2D de `VIEWS`. Les vues du dessin sont des **projections des solides, lignes cachées
     éliminées** (`project_to_viewport`), comme un plan exporté de CAO ; objets en pointillé par-dessus.
   - **Vues** : face, côté, dessus, **iso** déplié ; pour une pièce qui plie : replié (dessus, côté,
     iso) **et un état intermédiaire** (mi-course), sinon on ne voit pas le mouvement.
   - **Pièces nommées** : numéros autour de la vue iso, reliés à la pièce par un trait, et légende
     (« 1 barre rigide en U, fentes ×4 ; 2 montant… »).
   - **Articulations visibles** : à chaque axe, une marque d'axe (cercle + croix) dans les vues où
     il est perpendiculaire, son nom (« pivot avant (Z) », « genou (Z) ») au moins sur un bras, un
     trait mixte le long de l'axe en iso, des **flèches de rotation** dans la vue intermédiaire ; le
     nombre total d'axes écrit (« 3 par bras, 12 en tout »).
   - **Détail agrandi** (2:1 ou 4:1) de la liaison critique : coupe d'un pivot avec l'empilement
     (brides, couches, jeux), le trou, la vis.
   - **Tableau des paramètres** sur la planche : toutes les cotes de conception, lues dans
     `params.yaml`, avec leur sens (« étage haut z 130,7-153,0 (4/5 de la hauteur du sac) »).
   - **Cotes** : hors-tout déplié et replié, interfaces (intérieur utile, fentes), hauteurs des
     étages ; une même cote une seule fois, sans ligne de rappel partagée entre deux chaînes.
   - **Titre de chaque vue** qui dit ce qu'elle montre (« REPLIÉ À MI-COURSE (dessus) - faces
     rapprochées de 37,6 chacune ; genoux rentrés de 68,5 »).
   - Le PNG du contrôle (`--png`, pièces pleines nommées, objets en rouge) est montré **avec** la
     planche : c'est la lecture « une pièce, un nom » qui complète le plan.

   **Lisibilité des planches (retour utilisateur du 2026-11-30 : traits trop fins, textes
   illisibles, trop de vues sur une image)** :
   - **Une vue par planche** : un SVG/PNG par vue (`<slug>_sketch_1_face.png`, `_2_cote`, `_3_dessus`,
     `_4_iso`, `_5_<détail>`…), plus une planche « paramètres » ; une vue de détail peut partager la
     planche d'une seule autre vue si elle s'y rapporte. Jamais toutes les vues sur une image.
   - **Échelle de lecture** : chaque planche est rendue à 2000 px de large environ. Le texte fait au
     moins **2 % de la hauteur de la vue** (titre 3 %), le trait visible au moins **0,25 % de la
     largeur de la planche** (objets en pointillé 0,7 × ce trait, annotations 0,5 ×). Ces tailles se
     calculent depuis la taille de la vue, pas en valeurs fixes.
   - **Regarde chaque PNG à sa taille réelle** avant de le montrer : un texte qu'on ne lit pas sans
     zoomer, une légende collée à un trait ou deux numéros qui se chevauchent se corrigent d'abord.
   - **Chaque élément cité dans le message doit se voir** dans au moins une planche. Une pièce
     cachée dans les vues normales (sous une autre, à l'intérieur) a sa propre vue : état
     intermédiaire du mouvement (tiroir tiré, couvercle ouvert) ou vue éclatée, avec un zoom.
   - Cotes et textes dans les unités d'affichage de la personne (règle 8 de `SKILL.md`) ; avec une
     virgule décimale, `lint_drawing` lit « 31,2 » comme 31 : écris l'étiquette avec la virgule et
     contrôle la cote par une étiquette jumelle à point décimal (même `Dimension`, `label` à point)
     passée à `lint_drawing` seulement.

   Pièges de projection (build123d 0.13) : passe toujours `look_at=(0, 0, 0)` à
   `project_to_viewport` (sinon il vise le centre de la forme et chaque appel a son propre repère) ;
   un point se place sur la page par calcul (visée `d = -origine/|origine|`, haut `u` = `up`
   orthogonalisé, droite `r = d × u`, puis `(P·r, P·u)` + décalage de la vue), pas en projetant
   une arête minuscule (renvoyée en 0,0). Les cotes d'un détail agrandi se contrôlent à part avec
   `lint_drawing(dims_detail, drawing_scale=S)`. Une planche complète met 2 à 3 minutes à sortir.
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
     FRAME = {"mass_kg": 0.8, "cg": (x, y)}   # masse et CdG du produit lui-même (vue de dessus) :
                                              # K6 l'ajoute aux objets. Sans lui, un cadre lourd
                                              # décentré passe K6 et le produit penche une fois porté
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
   Un échec que l'utilisateur accepte en connaissance de cause (ex. : maintien du sac par des bras
   placés au-dessus de son centre de gravité, que K3 ne compte pas) devient une ligne
   `"ÉCART ACCEPTÉ (utilisateur, date) : … raison"` en tête de `OPEN_ITEMS`, et est redit à chaque
   validation. Tous les autres échecs se corrigent.
4. **Faire valider** : montre le PNG et liste, en face, les exigences implicites retenues (étape 0),
   le résultat du contrôle, les hypothèses de `OPEN_ITEMS`, les cotes `estimée` / `[À PRÉCISER]` et
   les choix de `plan.md` qu'il matérialise. Demande explicitement :
   > Le croquis est-il bon ? (oui / corrections)
   Applique les corrections dans `params.yaml` (jamais seulement dans le script), puis recommence
   l'étape 3. Chaque correction acceptée change le plan : signale-la, et si elle touche une règle
   (épaisseur, jeu, marge), relance le calcul de `plan` concerné.
5. **Après validation**, demande la suite :
   > On passe à la **modélisation 3D** (`design`) ou d'abord à une **animation d'usage** (`animate` :
   > poser, porter, plier, étendre ; environ une heure, facultatif) ?

   Ne propose pas `concept` ici : les images produit attendent `check`, `simulate` et `slice`.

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
