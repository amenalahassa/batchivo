# /preflight design — script build123d conforme au plan (facultatif)

But : produire ou mettre à jour la géométrie à partir de `params.yaml`. Étape sautée si
l'utilisateur dessine lui-même (il applique alors `params.yaml` dans sa CAO).

## Prérequis

- `plan.md` et `params.yaml` existent.
- Le croquis 2D est **validé** (`sketch` à `done`) ; sinon lance `sketch` d'abord. Le modèle 3D
  reprend les vues et cotes du croquis ; un écart entre les deux est une erreur, pas un choix.
- Si une image `concept` a été retenue, son style (ligne « style produit » de `plan.md`) guide les
  congés, chanfreins et finitions, jamais les cotes.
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
4. Exécute, produis un aperçu et exporte le STEP (`<slug>.step`) et un STL de contrôle.
5. Vérifie visuellement l'aperçu avec l'utilisateur ; corrige.
6. Projet Onshape/FreeCAD au lieu d'un script : réécris les variables via onshape-mcp ou
   freecad-mcp, puis exporte le STEP.
7. Mode Batchivo : ajoute le STEP comme **nouvelle version** du modèle, avec la note « générée par
   /preflight design depuis params.yaml ».

## Sortie

Chemin du script et du STEP, aperçu, prochaine commande (`check`).
