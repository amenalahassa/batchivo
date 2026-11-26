# /preflight learn — capitaliser les résultats d'impression

But : que la deuxième pièce coûte moins d'itérations que la première. La mesure locale remplace
progressivement les règles génériques.

## Entrée

Résultats en langage naturel, photos, mesures (« le jeu de 0,20 glisse bien, 0,15 force »,
« cassé à 7 kg à l'encastrement », « déformé après 2 jours dans la voiture »). Mode Batchivo :
lis aussi les impressions terminées et leurs écarts.

## Étapes

1. Structure chaque résultat : pièce et version, impression, imprimante, filament, orientation,
   issue (`pass`, `fail`, `partial`), mesures, mode de rupture, photo.
2. **Calibrations** : pour une grille de jeux, retiens la plus petite valeur qui fonctionne pour
   chaque type d'ajustement et orientation. Une nouvelle valeur **remplace** l'ancienne sans
   l'effacer (historique conservé, `provenance: measured`, date, impression d'origine).
   Mode local : `preflight/calibration.yaml` ; Batchivo : calibrations.
3. **Échecs** : rattache le mode de rupture à une règle (`str.*`, `env.*`) ; si le résultat
   contredit une règle de la base, signale-le (candidat à corriger dans `kb/`, avec la source « essai
   atelier »).
4. Notes de la pièce : résous celles que l'essai valide, ajoute des notes `source: print` aux
   endroits de rupture.
5. Ajoute une ligne à `preflight/history.jsonl` (ou Batchivo) ; mets à jour l'indicateur
   « impressions jusqu'à la version vendable ».

## Sortie

Ce qui a été appris, calibrations mises à jour, règles contredites, prochaine commande
(`plan` à relancer si une valeur a changé, sinon `render`/`ship`).
