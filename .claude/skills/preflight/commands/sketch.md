# /preflight sketch — croquis 2D coté, à valider avant toute 3D

But : montrer la pièce **à plat, cotée**, avant d'investir dans une image produit ou un modèle 3D.
C'est le moment le moins cher pour corriger une proportion, une interface oubliée ou une cote
mal comprise. Aucune étape suivante (`concept` ou `design`) ne démarre tant que le croquis n'est
pas **validé par l'utilisateur**.

## Prérequis

- `plan.md` et `params.yaml` existent (sinon : `plan`).
- build123d-mcp connecté (serveur `build123d-mcp` du projet, version figée 0.3.91), ou build123d
  en local (`uv run --python 3.12 --with "build123d>=0.13,<0.14" python <script>`).

## Étapes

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
   - export `modeling/design/<slug>/<slug>_sketch.svg` (ExportSVG) et `.dxf` (ExportDXF).
3. **Exécuter et contrôler** via build123d-mcp : `execute_file`, puis `lint_drawing` sur le SVG
   (cotes qui ne correspondent pas à la géométrie, chevauchements), puis `render_drawing` pour
   obtenir le PNG à montrer. Corrige jusqu'à ce que `lint_drawing` ne signale plus rien de bloquant.
   (Ces outils de dessin sont marqués « déplacés vers draftwright » à partir de la 0.4 : garde la
   version figée, ou bascule vers draftwright lors d'une montée de version.)
4. **Faire valider** : montre le PNG et liste, en face, les cotes `estimée` / `[À PRÉCISER]` et les
   choix de `plan.md` qu'il matérialise. Demande explicitement :
   > Le croquis est-il bon ? (oui / corrections)
   Applique les corrections dans `params.yaml` (jamais seulement dans le script), puis recommence
   l'étape 3. Chaque correction acceptée change le plan : signale-la, et si elle touche une règle
   (épaisseur, jeu, marge), relance le calcul de `plan` concerné.
5. **Après validation**, demande la suite :
   > On passe à une **image produit** (`concept` : aperçu stylé pour le marché, payant) ou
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
