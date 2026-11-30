# Erreurs déjà faites, et le garde-fou qui les évite

Chaque ligne vient d'une vraie erreur sur un projet (le porteur d'escalade, novembre 2026). Relis
ce fichier au début de `design`, `check` et `simulate`. Quand une nouvelle erreur arrive, ajoute
une ligne : ce qu'on a vu, la cause, le garde-fou (de préférence un test ou un contrôle de script,
pas seulement une phrase).

## Conception (avant toute image)

| Ce qu'on a vu | Cause | Garde-fou |
|---|---|---|
| Le plateau du sac ne pouvait pas entrer : un crochet de chaque côté | On a dessiné la pièce en place, jamais le geste pour la poser | Pour chaque pièce : face d'impression, ordre de montage, geste de retrait, écrits **dès le croquis** ; `scripts/assembly.py` ([assembly.md](assembly.md)) |
| Les trois modules étaient piégés : rebord du crochet plus haut que la fente | Le crochet était vérifié au repos, pas pendant le geste | Coupe « au repos / soulevé » du crochet dans sa fente au croquis ; test d'agencement |
| Une rampe ajoutée pour l'impression a bloqué la boîte d'écouteurs | Une correction d'impression a été acceptée sans revérifier le montage | Toute correction de `check` (rampe, chanfrein, pont) relance `assembly.py` |
| Une version clip obligeait à retourner le produit pour sortir le plateau | Le geste n'était pas dans les critères | Règle : une pièce amovible s'enlève sans retourner le produit |
| `check` n'a signalé le plateau que comme un surplomb | `check` regarde chaque pièce seule | `check` le dit dans son rapport : « ne dit pas si elles se montent » |
| Images de style faites avant de savoir si le produit marchait | Les aperçus venaient juste après le croquis | Les aperçus (`concept`, planches de style, `render`) viennent après `check`, `simulate` et `slice` validés |

## Simulation

| Ce qu'on a vu | Cause | Garde-fou |
|---|---|---|
| La gourde « enfoncée » de 7 mm dans son module au départ | Les enveloppes convexes (CoACD) remplissaient le gobelet ; le maillage exact laissait 0,14 mm | Avant de croire une pénétration de départ, la mesurer sur le maillage exact ; sinon affiner ce corps seul (`coacd_bodies`) |
| Au pliage, la face arrière basculait à l'horizontale puis revenait | Genou à maillons empilés avec jeu axial : ancrages à 0,5 mm l'un de l'autre, donc une rotule | `pivot_span` prend toute l'épaisseur des maillons empilés ; `build` prévient sous 2 mm ; **regarder la vidéo avant de lire les chiffres** |
| Le pliage s'affaissait encore avec des pivots bien placés | Contraintes de pivot trop souples : 0,5 mm d'écart sur des ancrages à 4 mm incline un maillon de plusieurs degrés | `pivot_stiffness: stiff` pour un mécanisme libre (`plier`), dont on lit le mouvement ; vérifier la pose d'un corps libre sous gravité seule avant un scénario |
| Pivots raidis : 700 N lus sur un pivot pour porter 25 N | Bras en boucles fermées (contraintes redondantes) : raides, ils se tirent les uns contre les autres | Pivots souples (défaut) pour lire des forces ; contrôler qu'un pic en `porter` reste du même ordre que le poids |
| Marges FEA divisées par deux à tort (oreille, languette) | Réduction « entre couches » appliquée à des pièces qui plient dans le plan de leurs couches | Pour chaque job FEA, écrire l'orientation d'impression et le sens de la contrainte ; `anisotropy_factor` < 1 seulement si la charge sépare les couches |
| Une masse d'écouteurs restée 17 mm trop bas après une révision | Position tapée à la main dans `sim.yaml` | `point_mm: "geometry:<objet>"` lu dans `geometry.json` de l'export |
| Étiquettes de pièces périmées après une révision | Étiquettes indexées par volume | `build` refuse un volume sans étiquette (`allow_unlabeled` pour passer outre) |
| Un retrait jugé bloqué alors qu'il passait | Test contre tout l'assemblage, pièces posées après comprises | Retrait testé contre l'état démonté, dans l'ordre inverse |
| Un geste de crochet introuvable | Pas de rotation de 1° trop grossier | Planification à 0,1° et 0,25 mm |
| Choix de la pièce en FEA ambigu | `near_mm` compare le **centre de la pièce**, pas la zone | `near_mm` = centre du solide (liste des centres dans `build`) ; la zone se règle avec `crop_box_mm` |

## Outils

| Ce qu'on a vu | Cause | Garde-fou |
|---|---|---|
| Script Python cassé dans un heredoc bash | Apostrophes et `$` interprétés | Écrire les scripts avec l'outil d'écriture de fichiers, pas en heredoc |
| Python Windows ne lit pas `/tmp/...` | Chemin POSIX | Dossier de travail du projet ou scratchpad, chemin converti (`cygpath -w`) |
| `render_view` du MCP échoue avec `save_to` | Limite du serveur | Coupes 2D en matplotlib (`render_montage.py` du porteur) |
| Polygones sans fond dans une coupe | Variable de boucle réutilisée | Noms distincts ; vérifier l'image produite avant de la montrer |
| Réponse à un constat refusée (422) | Identifiant inventé | Lire les ids avec `get_preflight_review` avant `reply_preflight_review_item` |
| `sim.yaml` illisible après ajout des jobs FEA | Clés en ligne mêlées à un bloc YAML | Une clé par ligne ; recharger le YAML après chaque modification |
