# /preflight quick — mode express

But : une passe unique pour une petite pièce sans enjeu (pas porteuse, pas vendue, pas d'enfant,
pas de chaleur). Si l'une de ces conditions tombe pendant la passe, dis-le et bascule vers le
parcours complet (`intent`).

## Étapes

1. Une image ou une phrase d'usage, plus un STL/STEP s'il existe.
2. Fiche d'intention minimale : fonction, environnement, interface principale (3 questions au plus).
3. `pf.py triage` sur cette fiche : arrêts nets et matériaux éliminés.
4. Si une géométrie est fournie : contrôles de `check` (parois, porte-à-faux, trous, plateau).
5. Écris `quick.md` dans `work/<slug>/` : matériau conseillé, orientation, 3 à 5 points de
   vigilance avec leur règle.

## Sortie

Le conseil en 5 lignes et, si besoin, la raison de passer au parcours complet.
