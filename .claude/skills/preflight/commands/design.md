# /preflight design — script build123d conforme au plan (facultatif)

But : produire ou mettre à jour la géométrie à partir de `params.yaml`. Étape sautée si
l'utilisateur dessine lui-même (il applique alors `params.yaml` dans sa CAO).

## Prérequis

- Relis [`kb/pitfalls.md`](../kb/pitfalls.md) (erreurs déjà faites et leurs garde-fous).
- `plan.md` et `params.yaml` existent.
- Le croquis 2D est **validé** (`sketch` à `done`) ; sinon lance `sketch` d'abord. Le modèle 3D
  reprend les vues et cotes du croquis ; un écart entre les deux est une erreur, pas un choix.
- Le découpage en pièces et les gestes de montage sont écrits au croquis (`sketch_reqs.yaml`,
  `parts:`) ; sinon, retourne à `sketch`.
- build123d-mcp disponible, ou build123d installé en local. Sinon, propose l'installation
  (voir `ARCHITECTURE.md`) ou s'arrêter là.
- Le skill `cad` (earthtojake/text-to-cad) est utile s'il est installé : suis sa méthode
  d'inspection et de validation.

## Étapes

1. Écris le script dans `modeling/design/<slug>/<slug>.py` (ou le dossier de CAO de l'utilisateur),
   avec **toutes** les cotes lues depuis `params.yaml` (aucune constante magique dans le script).
2. Nomme les corps et les faces d'interface selon la convention `fit-<type>-<voisin>` (ex.
   `fit-slide-phone`) : `check` s'en sert pour mesurer les jeux sans deviner.
3. **Nomme et code chaque élément** selon `kb/nomenclature.md` :
   - modèle `<MOD>` ;
   - sous-modèles `<MOD>-S<n>` ;
   - pièces imprimées `<MOD>-P<nn>` ;
   - corps `<MOD>-P<nn>.<k>`.

   Dans le script, chaque corps reçoit son code et son nom en `label` (ex. `"PSV3-P03.2 axe"`), et
   les exports portent le code de la pièce (`PSV3-P03.stl`). Puis écris ou mets à jour
   `codes.yaml` :
   - `codes.py inventory` sur le STEP ;
   - `codes.py assign --previous codes.yaml` : une version suivante garde les codes et ne
     réutilise jamais un code retiré.
4. **Découpage en pièces et montage** ([`kb/assembly.md`](../kb/assembly.md)), repris du croquis
   (`parts:` de `sketch_reqs.yaml`). Avant de dessiner une accroche, vérifie pour chaque pièce :
   - la face posée à l'impression ;
   - sa place dans l'ordre de montage ;
   - le geste qui l'enlève (soulever, glisser, incliner, clipser).

   Dessine ensuite l'accroche pour que ce geste passe : jamais deux crochets face à face, un
   crochet plus bas que sa fente, quincaillerie comprise, et une pièce amovible qui s'enlève sans
   retourner le produit. Écris ces gestes dans `sim/assembly.yaml` dès maintenant et lance
   `scripts/assembly.py` **avant tout aperçu**, puis à chaque révision qui touche une accroche. Une correction pour
   l'impression (rampe, chanfrein) se revérifie aussi avec ce test.
5. Exécute, exporte le STEP (`<slug>.step`) et un STL de contrôle, et l'export des objets portés
   (`sim/geometry.json`, positions lues par `simulate`).
6. Vérifie la géométrie avec l'utilisateur sur des **visuels de contrôle** seulement : vues
   brutes, coupes de montage (au repos et pendant le geste). Pas de planche de style à ce stade.
7. **Style, sur visuels** — **seulement après `check`, `simulate` et `slice` validés** (règle 9
   de `SKILL.md`), quand le modèle fonctionne mais reste « basique » : propose 3 ou 4
   styles qui ne touchent pas aux cotes (formes des montants, congés, couleurs des bobines,
   ajours), chacun en **planche de rendus couleur** de la vraie géométrie (pyvista hors écran,
   une couleur par groupe de pièces, 3 vues : 3/4, dessus, détail). Un style est un dictionnaire
   de paramètres dans le script, pas une copie du modèle. Fais choisir, combiner ou rejeter, puis
   pour les motifs (ajours) une seconde planche sur le style retenu. Les options écartées restent
   dans le script pour une autre version. Suis la boucle question → visuel → validation de
   `concept`.
8. **Tests de validation du modèle** à chaque révision, avant de rendre la main :
   - relance `scripts/check_sketch.py --reqs <reqs> <script>` : K1–K8 doivent passer, ou leur
     écart être accepté par écrit ; un échec révèle souvent un vrai défaut (bras qui ne se plie
     pas à plat, porteur qui bascule) plus qu'une erreur de contrôle ;
   - pour chaque élément porteur ajouté (oreille, attache, clip), un calcul à la main de la
     charge et de la contrainte (×4 en sécurité) contre le matériau de `kb/materials.yaml`, noté
     dans `plan.md` ; le chemin de charge complet reste à `simulate` ;
   - `codes.py assign --previous codes.yaml` après toute retouche : une pièce retouchée garde son
     code ;
   - `scripts/assembly.py sim/assembly.yaml` : chaque pièce se pose et s'enlève par son geste ;
   - chaque correction du contrôle ou de l'outillage reçoit son test (`scripts/test_*.py`).
9. Projet Onshape/FreeCAD au lieu d'un script : réécris les variables via onshape-mcp ou
   freecad-mcp, puis exporte le STEP.
10. Mode Batchivo : ajoute le STEP comme **nouvelle version** du modèle, avec la note « générée par
   /preflight design depuis params.yaml ».

## Sortie

Chemin du script et du STEP, visuels de contrôle, résultat des tests de validation (dont
`assembly.py`), prochaine commande (`check`). Les planches de style viennent au retour, après
`slice`.
