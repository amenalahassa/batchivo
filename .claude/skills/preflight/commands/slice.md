# /preflight slice — tranchage Bambu Studio

But : produire un `.gcode.3mf` dont l'orientation et les réglages découlent du plan, sans ouvrir
l'interface de Bambu Studio.

## Prérequis

- Géométrie passée par `check` sans échec.
- Bambu Studio installé ; chemin de l'exécutable et version dans l'atelier. Vérifie
  `bambu-studio --help` : la CLI change d'une version à l'autre.
- Profils machine / process / filament exportés en JSON (la CLI applique mal certains presets
  externes : passer par des JSON exportés depuis Bambu Studio).

## Étapes

1. **Orientation imposée par le plan.** N'utilise pas `--orient` (l'auto-orientation n'optimise
   que les supports) ; applique la rotation du plan au modèle avant tranchage.
2. **Variantes bornées par les règles** : 2 à 4 combinaisons (parois, remplissage, hauteur de
   couche, supports) compatibles avec le plan. Ne fais varier un réglage pour la résistance que si
   une règle de `kb/` le justifie ; sinon, compare seulement temps, matière et supports.
3. Pour chaque variante :
   `bambu-studio --arrange 1 --load-settings "machine.json;process.json" --load-filaments
   "filament.json" --slice 0 --export-3mf <variante>.gcode.3mf <modele>`
4. Compare **temps, matière, volume de supports** (lus dans le 3MF tranché). Retiens la variante
   la moins coûteuse qui respecte le plan ; explique le choix. Le slicer ne prédit pas la
   résistance : ne le prétends pas.
5. Disposition : nombre d'exemplaires du plan ; affectation AMS selon les bobines chargées (Batchivo).
6. Écris `slice/` (variantes + `slice.md`). Mode Batchivo : enregistre la configuration retenue
   (temps, poids, températures, couche, remplissage, supports, réglages) pour l'imprimante.

## Sortie

Tableau des variantes, variante retenue et pourquoi, prochaine commande (`simulate` pour un assemblage articulé ou une charge mobile, `test` pour une
pièce porteuse ou un ajustement non calibré, sinon `print`).
