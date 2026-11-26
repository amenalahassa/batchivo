# /preflight print — envoi à l'imprimante

But : envoyer un `.gcode.3mf` tranché à l'imprimante. **Action physique : jamais sans
confirmation explicite de l'utilisateur dans la conversation, à chaque impression.**

## Voies possibles

1. **Envoi direct via Batchivo** (si l'outil d'envoi Bambu est disponible ; imprimante en mode LAN
   + Développeur) : préparation puis confirmation.
2. **Bambu Connect** : l'utilisateur confirme l'envoi dans l'application.
3. **Manuel** : donner le chemin du fichier à ouvrir dans Bambu Studio. Toujours possible.

## Étapes

1. Affiche le récapitulatif : imprimante, fichier, plateau, filament attendu dans chaque
   emplacement AMS et bobine réellement chargée (Batchivo), temps et poids estimés, et **image du
   plateau** si la caméra est accessible. Signale toute bobine qui ne correspond pas.
2. Demande : « Le plateau est-il vide et la bonne bobine chargée ? Je lance l'impression ? »
   Attends un oui explicite. Une confirmation ne vaut que pour cette impression.
3. Voie 1 : appelle la préparation puis la confirmation. Voie 2 ou 3 : donne les instructions.
4. Mode Batchivo : le travail d'impression est créé ; son statut suit l'imprimante.

## Sortie

Ce qui a été envoyé, où, et comment suivre l'impression. Prochaine commande après impression :
`learn`.
