# /preflight test — éprouvettes et protocole d'essai

But : réduire le risque avant l'impression complète, comme le font les concepteurs expérimentés :
imprimer la zone critique seule et des grilles de jeux, en moins d'une heure chacune.

## Modes

- **Calibration** (`/preflight test calibration`) : grille de jeux pour l'imprimante et le filament
  principaux, par type d'ajustement (`slide`, `press`, `snap`, `print-in-place`) et par
  orientation (axe vertical / horizontal).
- **Pièce** (par défaut) : éprouvettes listées dans `plan.md`.

## Éprouvettes

1. **Grille de jeux** : une série de paires arbre/alésage (ou languette/rainure) dont le jeu par
   côté varie autour de la valeur du plan, par pas de 0,05 mm, chaque paire gravée de sa valeur.
   Générée en build123d à partir de `params.yaml`.
2. **Zone critique** : la section la plus chargée découpée de la pièce, avec ses appuis, imprimée
   dans **l'orientation du plan**. Si `simulate` a tourné, c'est la liaison au pic de force le plus
   haut, et la charge d'essai part de ce pic (`sim/results.json`, `sim/fea.json`).
3. Exporte en STL/3MF dans `tests/`, puis passe par `slice`.

## Protocole

Rédige `tests/tests.md` : quoi imprimer, comment mesurer (pied à coulisse, quelle cote), comment
charger (ex. 2 × la charge du plan pendant 24 h, à la température max de `intent.yaml` si possible
— voiture au soleil, étuve), critères de réussite (repris de `success_criteria`), photo à prendre.
Pour une charge permanente, l'essai doit durer : le fluage ne se voit pas en 5 minutes
(`str.creep.datasheets`).

## Sortie

Liste des éprouvettes, temps estimé, protocole, prochaine commande (`slice` puis `learn`).
