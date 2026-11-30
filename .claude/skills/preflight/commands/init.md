# /preflight init — profil d'atelier

But : décrire une fois pour toutes ce avec quoi l'atelier imprime et vend. Toutes les autres
commandes lisent ce profil. C'est l'équivalent de la constitution de Spec Kit, mais il s'enrichit
à chaque impression (`learn`).

## Étapes

1. **Existant.**
   - Mode Batchivo : lis les imprimantes, connexions (modèle, AMS), bobines et types de filament.
   - Mode local : si `preflight/atelier.yaml` existe, affiche-le et demande ce qui a changé ;
     sinon copie `<skill>/templates/atelier.yaml` vers `preflight/atelier.yaml`.
2. **Compléter par dialogue**, une question à la fois, en proposant les réponses probables :
   - imprimantes : modèle, buses disponibles (diamètre, matière), enceinte fermée ou non, version
     de Bambu Studio installée ;
   - filaments réellement en stock (matière, marque, couleur) ;
   - pays d'établissement (règles UE ou non), canaux de vente (Etsy, MakerWorld, boutique, aucun),
     statut (particulier, micro-entreprise, société) ;
   - logiciel de CAO et **licence** (ex. Fusion « usage personnel » : pas d'usage commercial →
     règle `reg.cad.fusion-personal`) ;
   - **unités d'affichage** de la personne qui utilise le skill (`display`) : unité de longueur
     (cm par défaut, ou mm, ou pouces), système de pointures (EU, US, UK, CA, Mondopoint), système
     décimal (virgule ou point). Déduis une proposition de la langue et du pays, et demande ;
   - politique de sécurité : coefficients par durée de charge. Propose les défauts du modèle en
     disant qu'ils sont une **politique prudente de l'atelier, non sourcée** (provenance `policy`).
3. **Calibrations.** S'il n'existe aucun jeu mesuré pour l'imprimante principale et le filament
   principal, propose d'imprimer la grille de jeux (`/preflight test` en mode calibration, moins
   d'une heure). En attendant, les règles génériques s'appliquent avec `confidence: low`.
4. **Écrire** le profil (Batchivo ou `preflight/atelier.yaml`) et afficher un résumé : machines,
   matières, ce qui manque encore (`[À PRÉCISER]`).

## Sortie

Résumé de l'atelier + liste de ce qui manque + prochaine commande (`intent` ou `adopt`).
