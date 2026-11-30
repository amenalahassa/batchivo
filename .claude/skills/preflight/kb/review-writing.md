# Écrire un élément de revue Batchivo

Chaque constat, suggestion ou question publié dans une revue (`publish_preflight_review`,
`add_preflight_review_items`) doit se comprendre **sans deviner**. L'opérateur ne doit jamais se
demander : « est-ce que je dois faire quelque chose ? quoi ? quels sont mes choix ? ».

Retour de l'utilisateur sur la première revue du porteur d'escalade (2026-11-29) :
- les descriptions étaient vagues ;
- il fallait deviner si l'élément demandait une validation, alertait ou réclamait une correction, et
  quelles étaient les options ;
- des mots techniques n'étaient pas expliqués.

## Le titre dit l'action attendue

Commence le titre par l'action attendue :
- **À décider :** il faut choisir entre des options ;
- **À valider :** j'ai déjà corrigé, il faut confirmer ;
- **Question :** il me manque une information ;
- **Pour info :** rien à faire.

Exemple : « À décider : le plancher du haut du module écouteurs flotte dans le vide pendant
l'impression ».

## Le corps suit toujours le même cadre

```
**Ce qu'on a trouvé.** Une ou deux phrases, la pièce nommée par son code et son nom, et où elle est
(« sur PE-P17, le module des écouteurs, sous l'étage du haut »).

**Pourquoi c'est gênant.** Ce qui arrivera à la vraie pièce si on ne fait rien (« le plastique
tombe un peu avant de durcir, le dessous sera moche et moins solide »).

**Ce que tu dois faire.** Une phrase : accepter, rejeter, choisir une option, répondre à une
question, ou rien.

**Options.**
1. (recommandée) … : ce que ça change, ce que ça coûte (temps, matière, solidité, aspect).
2. … : ce que ça change, ce que ça coûte.
3. Ne rien faire : ce qui se passera.

**Mot expliqué.** Chaque terme technique en une phrase qu'un enfant de 5 à 10 ans comprend.
```

## Mots à toujours expliquer

| Mot | Explication simple |
|---|---|
| pont | la buse dépose un fil de plastique dans le vide entre deux appuis, comme une corde tendue entre deux chaises |
| porte-à-faux | une partie qui dépasse au-dessus du vide, sans rien dessous pendant l'impression |
| support | un échafaudage en plastique imprimé exprès dessous, qu'on arrache après |
| chanfrein | un petit coin coupé en biais, au lieu d'un angle droit |
| congé | un coin arrondi |
| pied d'éléphant | la première couche s'écrase un peu et déborde, comme le bas d'un pantalon trop long |
| jeu | le petit espace vide laissé exprès entre deux pièces pour qu'elles bougent sans frotter |
| jeu axial | ce petit espace, mais le long de la vis (entre deux pièces empilées) |
| pivot | l'endroit où deux pièces tournent l'une par rapport à l'autre autour d'une vis |
| interférence | deux pièces qui veulent occuper la même place : elles ne pourront pas se monter |
| trou en goutte | un trou en forme de goutte d'eau pointe en haut, pour que le haut du trou ne s'affaisse pas |
| marge | combien de fois la pièce est plus solide que ce qu'on lui demande (marge 2 = deux fois) |
| FEA | un calcul qui découpe la pièce en milliers de petits morceaux pour voir où elle force le plus |

## Gravité et action

| Gravité | Ce que l'opérateur doit faire |
|---|---|
| bloquant | la pièce ne marchera pas : choisir une correction avant d'aller plus loin |
| haute | gros risque : décider (corriger ou accepter le risque, en l'écrivant) |
| moyenne | à décider avant d'imprimer la version vendue |
| basse | amélioration possible : accepter, ou rejeter sans justification |
| info | rien à faire, c'est pour savoir |

Une suggestion qui répond à un constat reprend les options en détail. Une question n'a qu'une seule
demande, avec les réponses possibles listées.
