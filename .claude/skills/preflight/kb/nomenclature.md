# Nomenclature : un nom et un code pour chaque élément du modèle

But : que l'utilisateur et l'agent désignent la même chose sans ambiguïté. Par exemple : « le col
de PSV3-P01.13 casse », dans une réponse de la revue, dans `sim.md` ou dans une note Batchivo.

## Niveaux et format

| Niveau | Ce que c'est | Code | Exemple |
|---|---|---|---|
| Modèle | l'objet entier | `<MOD>`, 2 à 6 caractères, tiré du slug | `PSV3` (porte-sac-v3) |
| Sous-modèle | groupe fonctionnel (étage, module, sous-assemblage Fusion) | `<MOD>-S<n>` | `PSV3-S2` Étage du haut |
| Pièce | ce qui sort de l'imprimante d'un seul tenant (unité d'impression) | `<MOD>-P<nn>` | `PSV3-P03` Bras du haut avec axe et bague (avant gauche) |
| Corps | un corps CAO dans la pièce (bras, axe, bague) | `<MOD>-P<nn>.<k>` | `PSV3-P07.2` axe (gauche) |
| Zone | une partie nommée d'un corps | `<code>:<nom>` | `PSV3-P07.2:col`, `PSV3-P12.1:crochet-haut-g` |
| Éprouvette | pièce d'essai | `<MOD>-T<nn>` | `PSV3-T01` articulation seule |

- **Noms** en français, lisibles, de la forme type + position.
  - Position : avant/arrière, gauche/droite, haut/bas, et milieu. Elle se calcule par rapport aux
    éléments **du même type** : les 4 bras entre eux, les 6 axes d'une pièce entre eux.
  - L'avant est donné par `front` (par défaut `-y`).
  - Un nom choisi par l'utilisateur ou l'agent se fige avec `name_locked: true`.
- **Zones** : libres, en kebab-case, créées quand on en parle (col, crochet, lèvre, racine). On
  les ajoute à `zones:` sous le corps dans `codes.yaml` dès qu'elles servent deux fois.

## Stabilité

- Les codes vivent dans `work/<slug>/codes.yaml`, tenu par `scripts/codes.py`.
- Une nouvelle version de la CAO retrouve chaque pièce de la version précédente :
  1. par son chemin Fusion (occurrence et corps) quand on l'a ;
  2. sinon par son type et son volume, en prenant la plus proche.
- Une pièce nouvelle prend le **numéro suivant**. Le code d'une pièce disparue passe dans
  `retired` et n'est **jamais réutilisé**. Un vieux commentaire ne doit pas désigner une autre
  pièce.
- Les sous-modèles viennent du premier niveau des composants Fusion. À défaut, on les définit à la
  main (`manual: true`) et ils sont gardés d'une version à l'autre.
- Les clés ajoutées à la main sont conservées telles quelles. Par exemple `tests` (éprouvettes) et
  `review_part_keys` (clé de pièce dans la revue Batchivo → code).

## Où les codes apparaissent

- Revue Batchivo : le libellé de chaque pièce commence par son code (« PSV3-P03 · Bras du haut… »).
  Les constats citent les codes dans le titre ou le texte.
- `check.md`, `sim.md`, `tests.md` : chaque pièce ou corps cité porte son code.
- Scripts : build123d `label` et noms d'export (`PSV3-P03.stl`) ; `sim.yaml` peut viser
  `{solid: n}`, et le rapport traduit en code.
- Si l'utilisateur écrit un code dans une réponse, l'agent le résout par `codes.yaml` avant d'agir.
