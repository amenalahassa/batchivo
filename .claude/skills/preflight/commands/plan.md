# /preflight plan — plan de conception

But : fixer les décisions techniques **avant** de dessiner, chacune justifiée par une règle, une
calibration ou un calcul.

Prérequis : `risk.md` sans arrêt net. Refuse de fixer un jeu sur une cote d'interface `estimée` :
demande d'abord une mesure (règle `fit.measure-first`).

## Décisions, dans cet ordre

1. **Matériau** parmi les candidats de `risk.md`, en stock de préférence. Justifie avec les fiches
   (`pf.py material <nom>`).
2. **Orientation de chaque pièce par rapport à la charge principale** : la charge ne doit pas
   séparer les couches (`str.anisotropy.hook`). Si l'orientation idéale demande des supports,
   chiffre le compromis (supports, découpage, ou section renforcée).
3. **Découpage** si la pièce dépasse le plateau ou si deux orientations sont nécessaires : position
   des coupes hors des zones les plus chargées, type de joint (pions, queue d'aronde, vis + insert),
   orientation de chaque morceau (`dfam.split.*`).
4. **Jeux** de chaque interface : `pf.py clearance --fit <type> --printer <p> --material <m>
   --orientation <o> --atelier <a>`. Le résultat dit si la valeur vient d'une calibration ou d'une
   règle générique (`confidence`).
5. **Parois et détails** : `pf.py walls --nozzle <d>` ; trous horizontaux en goutte ; chanfrein
   au plateau ; porte-à-faux selon la machine et la buse (`dfam.overhang.*`) ; ponts.
6. **Quincaillerie** : vis directe ou insert (`hw.insert.*`), selon le couple et les démontages.
7. **Marge mécanique** de la section la plus chargée : `pf.py bend …` avec la résistance de la
   direction réellement sollicitée (Z si la charge sépare les couches) et la durée de charge. Une
   résistance sans source = `[À PRÉCISER]` (fiche technique du fabricant à fournir).
8. **Éprouvettes** à imprimer avant la pièce complète : grille de jeux pour chaque interface
   ajustée non calibrée, zone critique seule pour toute pièce porteuse.

## Écriture

- `plan.md` à partir de `<skill>/templates/plan.md` : chaque décision avec sa règle, sa source et sa
  confiance.
- `params.yaml` : les valeurs que la CAO doit utiliser (épaisseurs, jeux, diamètres de trous,
  chanfreins, orientation), avec unité et provenance. C'est l'entrée de `design`, des variables
  Onshape/FreeCAD, ou d'un prompt contraint pour Adam/Zoo.

## Sortie

Résumé des décisions, marge calculée et ses hypothèses, éprouvettes à imprimer, prochaine commande
(`sketch` : croquis 2D à valider, puis `design` ou conception par
l'utilisateur, puis `check`, `simulate`, `slice` ; `concept` facultatif seulement après).
