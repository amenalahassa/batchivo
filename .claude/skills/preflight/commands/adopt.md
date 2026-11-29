# /preflight adopt — partir d'un modèle existant ou en cours

But : entrer dans Préflight là où on en est (modèle téléchargé à adapter, pièce qui casse, projet
à moitié dessiné), sans recommencer à zéro.

## 1. Identifier la source et la lire

| Source | Lecture | Remarque |
|---|---|---|
| STEP | build123d-mcp si disponible, sinon build123d/OCP en Python | Meilleur cas : faces, trous, corps, volumes |
| 3MF projet (Bambu Studio, Orca) | maillage + réglages + orientation | Garder les réglages pour les comparer au futur plan |
| STL / OBJ | trimesh / manifold3d | Maillage seul : contrôles réduits, le dire |
| Lien MakerWorld / Printables / Thingiverse | télécharger **après accord** de l'utilisateur, lire la page de licence | Voir § 2 |
| Projet Onshape | onshape-mcp | Lire géométrie **et variables** |
| Projet FreeCAD | freecad-mcp | Idem |
| Script build123d / OpenSCAD | build123d-mcp, ou exécution locale | Le script est la source |
| Fusion | demander un export STEP | Rappeler `reg.cad.fusion-personal` si la pièce est vendue |

Si l'outil nécessaire manque, dis lequel installer (voir `ARCHITECTURE.md`, « Briques externes ») et
propose l'alternative (export STEP/STL).

## 2. Licence (avant tout travail sur un modèle tiers)

Lis la licence et applique `kb/regulations.yaml` : `reg.license.cc-nc`, `reg.license.paid-model`,
`reg.etsy.original-design`. Si la pièce est destinée à la vente sur Etsy, un modèle tiers ne peut
servir que de point de départ d'une conception originale : dis-le clairement.

## 3. Mesurer

Dimensions hors-tout, volume, épaisseurs minimales, trous (diamètre, axe), porte-à-faux, corps
séparés, surfaces planes au plateau. Note les mesures dans `work/<slug>/check/adopt-measures.json`.

## 4. Déduire l'intention

Propose des **hypothèses** à partir de la géométrie, au statut `déduit` :
« crochet en porte-à-faux, section 6 × 8 mm à l'encastrement, probablement porteur ; logement
de 70 mm de large, probablement pour un téléphone ». Pose-les à l'utilisateur sous forme de liste à
confirmer ou corriger, puis remplis `intent.yaml` comme dans `intent.md` (§ 3).

## 5. Nommer et coder

Tout modèle adopté reçoit sa nomenclature (`kb/nomenclature.md`) avant toute analyse :
modèle, sous-modèles, pièces imprimées, corps.

- **Source Fusion** : inventaire par le MCP Fusion (chemin d'occurrence, nom du corps, volume,
  centre, boîte), au format de `codes.py inventory`. Les composants de premier niveau donnent les
  sous-modèles.
- **Sinon** : `codes.py inventory <source.step>`.
- Les solides qui se touchent forment une pièce imprimée (`print_units`, ou un solide par pièce).
  Puis `codes.py assign --units … --previous work/<slug>/codes.yaml`.
- Montre la liste à l'utilisateur. Il peut renommer ; un nom choisi se fige avec
  `name_locked: true`.
- Une nouvelle version du même modèle garde les codes des pièces retrouvées.

## 6. Enregistrer

Mode Batchivo : crée le modèle (ou une nouvelle version d'un modèle existant) avec le fichier
source. Mode local : copie la source dans `work/<slug>/source/`.

## Sortie

Mesures clés, hypothèses à confirmer, statut de licence, prochaine commande (`clarify`).
