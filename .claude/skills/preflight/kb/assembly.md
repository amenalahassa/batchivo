# Concevoir pour l'impression ET pour le montage

Un produit imprimé en plusieurs pièces se fabrique deux fois :
1. chaque pièce sort seule de l'imprimante, posée sur une face ;
2. quelqu'un assemble ensuite ces pièces à la main, dans un ordre, avec des gestes.

La CAO doit marcher pour les deux. Une pièce parfaite en place peut être **impossible à poser** :
c'est un défaut aussi grave qu'une pièce qui casse.

Retour de l'utilisateur (2026-11-29, porteur d'escalade) : le plateau du sac avait des crochets
des deux côtés et ne pouvait entrer ni d'en haut, ni par le côté, ni en repliant. Le contrôle
`check` l'avait seulement signalé comme un surplomb à l'impression. Le test d'agencement a ensuite
trouvé que les trois modules étaient piégés eux aussi : leur crochet à rebord était plus haut que
la fente. Une boîte d'écouteurs, enfin, ne pouvait plus sortir de sa poche une fois la rampe
d'impression ajoutée.

## Dès le croquis : pour chaque pièce, écrire trois choses

On les écrit au croquis (`sketch_reqs.yaml`, `parts:`), avant la 3D et bien avant toute image ;
`design` les reprend dans `sim/assembly.yaml`.

| Quoi | Exemple | Où |
|---|---|---|
| Face posée à l'impression | « face à plat, extérieur sur le plateau » | `plan.md`, colonne d'orientation |
| Ordre de montage | « bâti vissé → modules → plateau → contenu » | `sim/assembly.yaml` → `sequence` |
| Geste pour l'enlever | « soulever de 2,5 mm, tirer vers soi » | `sim/assembly.yaml` → `gesture` + `path` |

Le geste s'écrit **avant** de dessiner l'accroche, pas après. Puis on dessine l'accroche pour que
ce geste passe.

## Règles d'accroche

- **Deux crochets face à face ne se posent pas.** Il faut un côté qui bouge : clip souple,
  baïonnette (poser puis glisser), ou un seul côté à crochet.
- **Un crochet qui passe dans une fente** doit y entrer avec son rebord. Hauteur du crochet +
  rebord ≤ hauteur de la fente − jeu, au moins pendant le geste (soulever, incliner). Le bout
  arrondi d'une fente oblongue réduit la hauteur utile près des extrémités : on taille le crochet
  à la forme de la fente sur toute la partie qui y passe.
- **Une pièce amovible s'enlève sans retourner le produit** et sans outil, sauf choix écrit de
  l'utilisateur. Le poussoir d'un clip est accessible par le dessus.
- **La quincaillerie compte** : têtes de vis, écrous et rondelles sont des obstacles pendant le
  geste. On les déclare dans `hardware`.
- **Ce qu'on ajoute pour l'impression** (rampe, chanfrein, support intégré) ne doit pas fermer un
  passage de montage. On le vérifie avec le test, pas à l'œil : une rampe de 4 mm suffisait à
  bloquer la boîte d'écouteurs.
- **Le contenu fait partie du montage** : téléphone, boîte, gourde, sac se posent et se sortent
  aussi. On les ajoute à la séquence avec des coins arrondis comme les vrais (r ≥ 6 pour un
  téléphone en coque), sinon une boîte à angles vifs touche les congés intérieurs sans que ce soit
  réel.
- **Un clip** se dimensionne : déformation ε = 1,5 · e · δ / L² sous 2 % en PETG (e épaisseur
  qui plie, δ flèche, L longueur), et effort P = 3 · E · I · δ / L³ à garder sous ~10 N pour un
  geste au doigt.

## Pendant `simulate` : le test d'agencement

`scripts/assembly.py sim/assembly.yaml` rejoue la séquence sur les maillages, sans physique.
1. **Directions libres.** Une pièce qui ne sort dans aucune direction, et qui n'a pas de geste,
   est piégée.
2. **Gestes.** Chaque geste est rejoué au montage (contre les pièces déjà posées) et au retrait
   (démontage dans l'ordre inverse).
3. **Position montée.** Une interférence au repos est un bloquant à corriger d'abord.

Une partie souple qui passe en pliant se déclare par `flex` : le test la signale « à vérifier »,
et on vérifie sa flexion par le calcul ci-dessus ou par une éprouvette.

Quand un geste ne passe pas et qu'on ne voit pas pourquoi, il faut chercher un chemin dans une
coupe 2D (y, z, angle) : une recherche en largeur sur une grille de translations de 0,25 mm et de
rotations de 0,1° autour de l'accroche dit s'il existe un chemin, et lequel. Les rotations de
1° sont trop grossières pour une pièce haute (le bas bouge de plusieurs mm par degré).

## Dans la revue

Chaque blocage devient un constat « À décider » (kb/review-writing.md) :
- la pièce et le geste qui ne passe pas ;
- la pièce touchée et l'endroit ;
- les options de correction, avec leur coût.

Un geste qui passe devient une ligne de la notice de montage (`ship`).
