# /preflight check — contrôles de la géométrie

But : comparer la géométrie réelle au plan et à la machine, avec des contrôles **mesurés**, pas
jugés sur une image.

## Entrée

STEP de préférence (contrôles complets) ; 3MF ou STL sinon (contrôles réduits, à signaler).

## Contrôles

Mesure avec build123d-mcp (STEP) ou trimesh/manifold3d (maillage), puis compare à `params.yaml`
et aux règles :

| Contrôle | Règles |
|---|---|
| Maillage étanche, manifold, corps séparés | `mesh.*` |
| Parois : multiples de la largeur d'extrusion, pas entre une et deux lignes | `dfam.wall.*` |
| Porte-à-faux selon l'**orientation du plan**, la machine et la buse | `dfam.overhang.*` |
| Ponts | `dfam.bridge.max` |
| Trous horizontaux en goutte ; trous verticaux petits sous-dimensionnés | `dfam.hole.*` |
| Chanfrein au plateau (pied d'éléphant) | `dfam.chamfer.bed` |
| Jeux entre corps nommés `fit-*` contre le plan | `fit.*` |
| Section critique contre la section du calcul de marge | `str.*` |
| Direction de la charge contre l'axe Z d'impression | `str.anisotropy.hook` |
| Encombrement contre le plateau de l'imprimante | atelier |

Un écart = une alerte : gravité, valeur mesurée, valeur attendue, règle, correction proposée.

## Écriture

- `check/check.md` (et les mesures en JSON). Chaque pièce ou corps cité porte son code de
  `codes.yaml` (`kb/nomenclature.md`). Si `codes.yaml` manque ou si la CAO a changé, le créer ou
  le mettre à jour d'abord (`codes.py assign --previous`).
- **Revue Batchivo** (`publish_preflight_review`) :
  - chaque pièce publiée porte son code (`code`, et libellé « PSV3-P03 · nom ») et son
    sous-modèle ;
  - les constats citent les codes ;
  - `codes.yaml` → `review_part_keys` garde la correspondance clé de revue → code.
  - Quand l'utilisateur répond avec un code (ex. « PSV3-P07.2:col »), le résoudre par
    `codes.yaml` avant d'agir.
- Mode Batchivo : chaque alerte devient une **note épinglée** à l'endroit mesuré (position,
  normale ; couche si G-code), avec `source: preflight`, `rule_id`, gravité et valeur mesurée. Les
  notes ouvertes de la version précédente sont résolues ou reportées.

## Sortie

Nombre d'alertes par gravité, les échecs d'abord avec leur correction, prochaine commande
(`design`/CAO si échec, sinon `slice` ou `test`).
