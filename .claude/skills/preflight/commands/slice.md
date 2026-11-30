# /preflight slice — tranchage Bambu Studio

But : produire un `.gcode.3mf` dont l'orientation et les réglages découlent du plan, sans ouvrir
l'interface de Bambu Studio.

## Prérequis

- Géométrie passée par `check` sans échec.
- Bambu Studio installé ; chemin de l'exécutable et version dans l'atelier. Vérifie
  `bambu-studio --help` : la CLI change d'une version à l'autre.
- Profils machine / process / filament exportés en JSON (la CLI applique mal certains presets
  externes : passer par des JSON exportés depuis Bambu Studio).

## Valider le découpage avec l'utilisateur (avant de trancher)

Demande comment procéder, avec ta proposition déjà faite : l'utilisateur valide ou corrige. Ne
tranche rien avant son accord.

1. **Pièces imprimées.** Qu'est-ce qui forme en réalité **une seule pièce**, et non plusieurs
   petites parties ? Exemples :
   - un assemblage imprimé en place (axe et bague avec jeu) ;
   - des corps qui se touchent dans la CAO et doivent sortir d'un seul tenant ;
   - à l'inverse, des parties à imprimer séparément puis assembler.
   Propose le regroupement déduit des contacts et des jeux (`print_units` de `codes.yaml`), avec
   les codes `<MOD>-Pnn`.
2. **Ce qui va de pair.** Pièces à imprimer ensemble (paire gauche/droite, même matériau ou
   couleur, assemblage à tester ensemble) ; nombre d'exemplaires.
3. **Plateaux.** Quelles pièces sur quel plateau ? Propose une répartition selon la taille du
   plateau, le matériau et la couleur (AMS), l'orientation de chaque pièce, le risque (une pièce
   d'essai seule d'abord) et la durée.
4. **Orientation et supports** de chaque pièce, avec la règle qui les justifie (orientation du
   plan, `str.anisotropy.hook`, `dfam.overhang.*`).

Note le découpage validé dans `slice/slice.md` (pièces, plateaux, orientations), puis tranche.

## Étapes

1. **Orientation imposée par le plan.** N'utilise pas `--orient` (l'auto-orientation n'optimise
   que les supports) ; applique la rotation du plan au modèle avant tranchage.
2. **Variantes bornées par les règles** : 2 à 4 combinaisons (parois, remplissage, hauteur de
   couche, supports) compatibles avec le plan. Ne fais varier un réglage pour la résistance que si
   une règle de `kb/` le justifie ; sinon, compare seulement temps, matière et supports.
3. Pour chaque variante :
   `bambu-studio --arrange 1 --load-settings "machine.json;process.json" --load-filaments
   "filament.json" --slice 0 --export-3mf <variante>.gcode.3mf <modele>`
   La CLI n'écrit rien sur la console : lire `result.json` (dossier courant) pour le code et le
   message d'erreur. Pas d'arrangement automatique (`--arrange 1` coupe un plateau de grandes
   pièces en deux) : place les pièces toi-même sur leur ombre réelle, avec la bordure au bord et
   entre les pièces (exemple : `place` dans `modeling/design/porteur-escalade/slice.py`), puis
   `--arrange 0`. Fais-le **avant** de proposer le découpage : un plateau qui ne tient pas se dit
   à l'utilisateur au moment de la validation, pas après. Écart entre pièces hautes à supports
   arborescents : 20 mm (« G-code conflicts » à 11 mm) ; une couleur : `enable_prime_tower: 0`.
   Erreur -61 « Filaments are not compatible with the plate type » : régler
   `curr_bed_type` dans le process (PETG : « Textured PEI Plate »). Les pièces qui ne tiennent
   qu'en diagonale se placent avant la CLI (`--arrange 0`), l'arrangement automatique ne les
   tourne pas ; exemple : `modeling/design/support-chaussures/slice.py`.
   **Profils** : aplatir avec `scripts/bambu_profiles.py` (héritage + fichiers « template » de
   Bambu 2.x) puis `check_machine(machine, "A1")` : sans les templates, le G-code de démarrage
   est le générique (pas de mise à niveau ni de purge de la machine).
4. Compare **temps, matière, volume de supports** (lus dans le 3MF tranché). Retiens la variante
   la moins coûteuse qui respecte le plan ; explique le choix. Le slicer ne prédit pas la
   résistance : ne le prétends pas.
5. **Contrôle des plateaux** : `scripts/check_plates.py <*.gcode.3mf> --roles roles.json
   --variants variants.json --out slice/` lit le G-code réellement produit (bordure, supports,
   purge), mesure chaque pièce au plateau et applique les règles `plate.*` de `kb/rules.yaml` :
   pièce haute et étroite sur un plateau mobile, longue pièce PETG sans bordure, fente qui se
   soude au premier niveau. Il dit aussi si un plateau en diagonale est plein, propose les
   fusions de plateaux et compare « tout d'un coup » à « éprouvettes → premier exemplaire →
   série » (matière exposée avant validation). Vérifier dans le G-code qu'une bordure existe :
   la bordure automatique peut n'en mettre aucune ; `brim_ears` ne sort pas en CLI. Il lit aussi
   les réglages du 3MF : dessus plein ≥ 0,5 mm (`slice.top.thickness`), ralentissement des
   couches courtes actif (`slice.min-layer-time`), profil de filament étalonné
   (`print.calibration`, policy `calibrated_marks`).
   **Moins de plateaux** : les pièces plus longues que le plateau se rangent en bandes parallèles
   à la diagonale (`scripts/pack_diagonal.py`) : une bande à la distance b de la diagonale
   accepte une longueur S·√2 − 2b, donc les pièces courtes vont dans les coins. Verser les
   plateaux « droits » de même réglage dans ces coins ; `check_plates` donne le minimum trouvé
   par réglage (« Nombre de plateaux par réglage »).
6. Disposition : nombre d'exemplaires du plan ; affectation AMS selon les bobines chargées (Batchivo).
7. Écris `slice/` (variantes + `slice.md`). Mode Batchivo : enregistre la configuration retenue
   (temps, poids, températures, couche, remplissage, supports, réglages) pour l'imprimante.
   Revue Batchivo : publier une nouvelle revue avec **seulement** les `slice_files` (mêmes clés
   que la revue précédente) ; elle reprend le modèle 3D, l'assemblage, les vidéos et les codes de
   la dernière revue de l'idée (`kb/review-writing.md`, « Publier une nouvelle revue »).

## Sortie

Tableau des variantes, variante retenue et pourquoi, prochaine commande (`simulate` pour un assemblage articulé ou une charge mobile, `test` pour une
pièce porteuse ou un ajustement non calibré, sinon `print`).
