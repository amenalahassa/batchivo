# /preflight intent — fiche d'intention

But : capturer **à quoi sert la pièce**, sans aucune géométrie. C'est l'information que ni la
CAO, ni le slicer, ni les outils d'IA ne demandent, et c'est elle qui évite les erreurs les plus
chères.

## 1. Demander une image d'abord

Avant tout texte, demande (sauf si l'utilisateur en a déjà joint) :

> Peux-tu joindre une ou plusieurs images ? Le plus utile, dans l'ordre :
> 1. une photo de **l'endroit où la pièce sera utilisée** (ex. l'appuie-tête, le mur, le guidon) ;
> 2. une photo des **pièces voisines avec une référence d'échelle** (carte bancaire 85,6 × 54 mm,
>    règle, grille imprimée) ;
> 3. une image d'inspiration, ou un croquis.
> Pas d'image ? Décris simplement l'usage, on continue.

Si l'utilisateur veut une image concept et que la génération d'images Batchivo (Replicate) est
disponible, propose-la, mais ne la lance qu'à sa demande (coût).

## 2. Lire les images

Pour chaque image, extrais des **hypothèses**, jamais des verdicts :
- type de pièce, environnement (voiture, extérieur, cuisine, enfant…), direction probable de la
  charge, interfaces (ce qui s'emboîte, se visse, se clipse) → statut `déduit` ;
- cotes lisibles grâce à la référence d'échelle → statut `estimée`, avec la référence utilisée.
  N'estime jamais une cote sans référence d'échelle visible.

Range les images dans `work/<slug>/images/` (ou rattache-les au modèle/idée Batchivo).

## 3. Remplir la fiche

Pars de `<skill>/templates/intent.yaml`. Champs obligatoires :
- `function` : ce que fait la pièce, en une phrase ;
- `loads[]` : valeur (N ou kg), direction par rapport à la pièce, **durée** (`permanent`,
  `cyclic`, `shock`, `short`), nombre de cycles si cyclique ;
- `environment` : température max d'usage (°C) et sa source, UV, humidité, contact alimentaire
  revendiqué, usage par des enfants, chimie ;
- `interfaces[]` : pièce voisine, type d'ajustement (`slide`, `press`, `snap`, `screw`, `insert`,
  `print-in-place`, `none`), cotes avec leur statut ;
- `quantity`, `sales_channel`, `country` ;
- `success_criteria[]` : mesurables (« tient 5 kg pendant 24 h à 70 °C sans déformation visible »).

Questions à poser **toujours** avant de continuer : « Un produit du commerce fait-il déjà ça pour
moins cher ? » et « L'impression FDM est-elle le bon procédé (sinon : découpe, injection, achat) ? »
Note la réponse dans `alternatives`.

Tout champ inconnu vaut `[À PRÉCISER]`. Aucune valeur inventée.

## 4. Valider

`python <skill>/scripts/pf.py validate work/<slug>/intent.yaml`

Corrige les erreurs de schéma. Écris `intent.md` : résumé lisible, images, liste des
`[À PRÉCISER]` et des valeurs `déduit` / `estimée`.

## Sortie

Résumé de la fiche, nombre de points à préciser, prochaine commande : `clarify` s'il reste des
`[À PRÉCISER]` ou des `déduit` sur les charges et l'environnement, sinon `risk`.
