# /preflight risk — tri du risque

But : arrêter tôt ce qui ne doit pas être imprimé ou vendu, éliminer les matériaux inadaptés et
lister les obligations, avant la moindre géométrie.

## Étapes

1. `python <skill>/scripts/pf.py triage work/<slug>/intent.yaml --atelier <atelier>`
   (mode Batchivo : exporte d'abord l'atelier en YAML temporaire au format du modèle).
2. Lis le JSON :
   - `stop[]` : **arrêt net**. Explique la règle et la source, propose l'alternative (acheter un
     produit certifié, autre procédé). Ne continue pas sans que l'utilisateur reformule le besoin.
   - `eliminated_materials[]` : matériau, raison, règle.
   - `candidate_materials[]` : restants, avec leurs points d'attention (ex. ASA : adhésion Z faible
     sans enceinte).
   - `warnings[]` : fluage sous charge permanente, anisotropie, UV, humidité, fatigue.
   - `obligations[]` : GPSR, responsabilité du fait des produits, Etsy, licence CAO, jouets.
3. Si un matériau candidat n'est pas en stock dans l'atelier, dis-le.
4. Écris `risk.md` à partir de `<skill>/templates/risk.md` : classe de risque, arrêts, matériaux
   éliminés et candidats, alertes, obligations, questions ouvertes. Chaque ligne cite son `id`.
5. Mode Batchivo : enregistre le résumé dans le dossier de conception et marque l'étape `risk`.

## Sortie

Verdict en une phrase (« continuer avec PETG ou ASA », ou « arrêt : … »), les 3 alertes
principales, prochaine commande (`plan`).
