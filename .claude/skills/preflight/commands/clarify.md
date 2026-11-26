# /preflight clarify — questions classées par risque

But : lever les inconnues qui changent le verdict, pas celles qui changent la couleur.

## Étapes

1. `python <skill>/scripts/pf.py validate work/<slug>/intent.yaml` : récupère les `[À PRÉCISER]`,
   les valeurs `déduit` et `estimée`.
2. Classe-les par impact sur le risque, dans cet ordre :
   1. catégorie à arrêt net possible (enfant, alimentaire, sécurité des personnes, EPI) ;
   2. température max d'usage et exposition (soleil, voiture, extérieur) ;
   3. charges : valeur, direction, **durée** ;
   4. cotes des interfaces ajustées (glissant, serré, clip) ;
   5. canal de vente et pays ;
   6. le reste.
3. Pose **au plus 5 questions**, une à la fois, chacune avec une réponse recommandée et 2 à 4
   options. Exemple : « Température max : la pièce reste-t-elle dans une voiture en plein soleil ?
   Recommandé : oui → 80 °C (règle `env.car.dashboard`) ».
4. Une cote d'interface ajustée ne passe à `mesurée` que si l'utilisateur donne une mesure au pied
   à coulisse : ne la déduis pas d'une photo.
5. Mets à jour `intent.yaml` après chaque réponse, puis relance `validate`.

## Sortie

Ce qui a changé, ce qui reste à préciser (et pourquoi c'est acceptable), prochaine commande
(`risk`).
