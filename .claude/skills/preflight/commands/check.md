# /preflight check — contrôles de la géométrie

But : comparer la géométrie réelle au plan et à la machine, avec des contrôles **mesurés**, pas
jugés sur une image.

## Entrée

STEP de préférence (contrôles complets) ; 3MF ou STL sinon (contrôles réduits, à signaler).

## Contrôles

Mesure avec build123d-mcp (STEP) ou trimesh/manifold3d (maillage), puis compare à `params.yaml`
et aux règles. Pour un assemblage STEP de plusieurs pièces, `scripts/check_parts.py` fait le
gros des mesures en une passe et écrit `check/check.json` :
- orientation de chaque pièce (face posée qui minimise la surface à supporter, ou `--orient`) ;
- porte-à-faux, ponts, épaisseur des parois, trous, chanfrein au plateau ;
- interférences et jeux entre pièces ; les paires articulées se déclarent avec `--moving` ;
- répartition des pièces par plateau.

```
uv run --python 3.12 --with "build123d>=0.13,<0.14" --with pyyaml --with numpy --with trimesh \
  --with rtree --with scipy --with networkx python <skill>/scripts/check_parts.py \
  --step <slug>.step --codes codes.yaml --out work/<slug>/check [--moving PE-P01,PE-P03 ...]
```

Avant, mets `codes.yaml` à jour **avec les étiquettes** :
`codes.py inventory <step> --labels <labels.json>`, puis `codes.py assign --previous codes.yaml`.
Sans `--labels`, plus aucune pièce ne se reconnaît. `assign` refuse alors d'écrire s'il devait
retirer plus de la moitié des codes.

Une interférence entre pièces est un échec : corrige la CAO et recontrôle avant de publier.
`check` mesure les pièces en place ; il ne dit pas si elles **se montent**. Un pied en crochet
sous un rebord se voit ici comme un simple surplomb : lance aussi le test d'agencement
(`scripts/assembly.py`, voir `simulate` étape 0 et `kb/assembly.md`) dès qu'une pièce s'accroche,
se clipse ou s'enlève.
Vérifie aussi l'ordre des opérations de style : un congé posé sur une arête rentrante ajoute de la
matière, y compris dans un jeu.

Les contrôles et leurs règles :

| Contrôle | Règles |
|---|---|
| Maillage étanche, manifold, corps séparés | `mesh.*` |
| Parois : multiples de la largeur d'extrusion, pas entre une et deux lignes | `dfam.wall.*` |
| Porte-à-faux selon l'**orientation du plan**, la machine et la buse | `dfam.overhang.*` |
| Ponts | `dfam.bridge.max` |
| Trous horizontaux en goutte ; trous verticaux petits sous-dimensionnés | `dfam.hole.*` |
| Chanfrein au plateau (pied d'éléphant) | `dfam.chamfer.bed` |
| Détails < 0,5 mm dans le plan ; plots isolés < 2 mm (à éviter) ou < 5 mm (parois seules), qui durent ≥ 2 mm de haut | `dfam.feature.min-xy`, `dfam.pin.min` |
| Texte en relief ou gravé ; angles intérieurs vifs des pièces qui portent (revue de la CAO, pas de mesure) | `dfam.text.min`, `dfam.fillet.stress` |
| Jeux entre corps nommés `fit-*` contre le plan | `fit.*` |
| Section critique contre la section du calcul de marge | `str.*` |
| Direction de la charge contre l'axe Z d'impression | `str.anisotropy.hook` |
| Encombrement contre le plateau de l'imprimante | atelier |

Un écart = une alerte : gravité, valeur mesurée, valeur attendue, règle, correction proposée.

## Écriture

- `check/check.md` (et les mesures en JSON). Chaque pièce ou corps cité porte son code de
  `codes.yaml` (`kb/nomenclature.md`). Si `codes.yaml` manque ou si la CAO a changé, le créer ou
  le mettre à jour d'abord (`codes.py assign --previous`).
- **Revue Batchivo** (`publish_preflight_review`). Chaque élément suit
  [`kb/review-writing.md`](../kb/review-writing.md) :
  - un titre qui commence par l'action attendue (À décider, À valider, Question, Pour info) ;
  - un corps en quatre parties : ce qu'on a trouvé, pourquoi c'est gênant, ce que tu dois faire, options ;
  - chaque mot technique expliqué simplement.

  En plus :
  - chaque pièce publiée porte son code (`code`, et libellé « PSV3-P03 · nom ») et son
    sous-modèle ;
  - les constats citent les codes ;
  - `codes.yaml` → `review_part_keys` garde la correspondance clé de revue → code.
  - Quand l'utilisateur répond avec un code (ex. « PSV3-P07.2:col »), le résoudre par
    `codes.yaml` avant d'agir.
  - Une nouvelle revue reprend la précédente de la même idée (pièces, maillages, tranches,
    vidéos, codes) : n'envoyer que ce qui a changé, avec les mêmes clés
    ([`kb/review-writing.md`](../kb/review-writing.md#publier-une-nouvelle-revue--nenvoyer-que-ce-qui-a-changé)).
- Mode Batchivo : chaque alerte devient une **note épinglée** à l'endroit mesuré (position,
  normale ; couche si G-code), avec `source: preflight`, `rule_id`, gravité et valeur mesurée. Les
  notes ouvertes de la version précédente sont résolues ou reportées.

## Sortie

Nombre d'alertes par gravité, les échecs d'abord avec leur correction, prochaine commande
(`design`/CAO si échec, sinon `slice` ou `test`).
