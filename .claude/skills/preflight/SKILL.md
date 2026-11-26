---
name: preflight
description: "Préflight : anticiper les problèmes de conception d'une pièce fonctionnelle imprimée en 3D (FDM) avant de l'imprimer, en partant de son usage réel. Commandes : init, intent, adopt, clarify, risk, plan, design, check, slice, print, test, learn, render, ship, quick, status. Utilise ce skill quand l'utilisateur lance /preflight, veut vérifier ou concevoir une pièce imprimée qui doit tenir une charge, s'emboîter, résister à la chaleur ou être vendue (Etsy, GPSR), part d'une photo, d'une idée ou d'un modèle existant (STL, STEP, 3MF, MakerWorld, Onshape, FreeCAD), ou demande le bon matériau, l'orientation, les jeux, le découpage ou les réglages Bambu d'une pièce."
argument-hint: "<commande> [arguments]  — ex. /preflight intent porte-sac 5 kg pour appuie-tête de voiture"
user-invocable: true
---

# Préflight

Préflight relie l'**usage prévu** d'une pièce à sa géométrie, au matériau, à la machine réelle de
l'atelier et au cadre de vente, **avant** l'impression. Le modèle de fonctionnement est celui de
Spec Kit : chaque commande produit un artefact que la suivante lit, avec des points d'arrêt.

Architecture complète et justification : [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Entrée utilisateur

```text
$ARGUMENTS
```

Le premier mot est la commande. Le reste est l'argument de la commande. Sans commande, lance
`status`. Commande inconnue : liste les commandes et arrête-toi.

| Commande | Fichier | Rôle |
|---|---|---|
| `init` | [commands/init.md](commands/init.md) | Profil d'atelier (imprimantes, buses, filaments, calibrations, pays, canaux, licence CAO) |
| `intent` | [commands/intent.md](commands/intent.md) | Fiche d'intention à partir d'**images d'abord**, puis de texte |
| `adopt` | [commands/adopt.md](commands/adopt.md) | Partir d'un modèle existant ou en cours ; déduire l'intention à confirmer |
| `clarify` | [commands/clarify.md](commands/clarify.md) | Au plus 5 questions, classées par impact sur le risque |
| `risk` | [commands/risk.md](commands/risk.md) | Tri : arrêt net, matériaux éliminés, obligations de vente |
| `plan` | [commands/plan.md](commands/plan.md) | Matériau, orientation selon la charge, jeux, parois, marge calculée, éprouvettes |
| `design` | [commands/design.md](commands/design.md) | Script build123d conforme au plan (facultatif) |
| `check` | [commands/check.md](commands/check.md) | Contrôles déterministes de la géométrie contre le plan et la machine |
| `slice` | [commands/slice.md](commands/slice.md) | Tranchage Bambu Studio en ligne de commande, orientation imposée, variantes |
| `print` | [commands/print.md](commands/print.md) | Envoi à l'imprimante, **uniquement après confirmation explicite** |
| `test` | [commands/test.md](commands/test.md) | Éprouvettes (grille de jeux, zone critique) et protocole d'essai |
| `learn` | [commands/learn.md](commands/learn.md) | Résultats d'impression → calibrations et historique |
| `render` | [commands/render.md](commands/render.md) | Images de vente : rendu Blender de la vraie géométrie + retouche IA |
| `ship` | [commands/ship.md](commands/ship.md) | Dossier de vente : sécurité GPSR, avertissements, licences, coût |
| `quick` | [commands/quick.md](commands/quick.md) | Mode express pour une petite pièce sans enjeu |
| `status` | (ci-dessous) | Où en est chaque pièce, et la prochaine commande utile |

Lis **uniquement** le fichier de la commande demandée, puis suis-le en entier.

## Règles qui valent pour toutes les commandes

1. **Aucun chiffre ne sort de ta tête.** Jeu, épaisseur, température, angle, marge, coût : chaque
   valeur vient d'une règle de `kb/` (cite son `id`), d'une calibration de l'atelier, d'une mesure
   de l'utilisateur ou d'un calcul de `scripts/pf.py`. Ordre de priorité : **mesure de l'atelier >
   règle de la base > défaut prudent**. Si aucune source n'existe, écris `[À PRÉCISER]` au lieu
   d'une valeur.
2. **Une image sert à comprendre l'intention, jamais à rendre un verdict.** Ce que tu déduis d'une
   image a le statut `déduit` ; une cote lue sur une photo a le statut `estimée`. Seule une
   confirmation ou une mesure de l'utilisateur fait passer une valeur à `validé` / `mesurée`.
3. **Porter les contradictions.** Quand les sources d'une règle divergent (champ `contradictions`),
   dis-le et propose l'éprouvette qui tranche, au lieu de choisir en silence.
4. **Chaque alerte est actionnable** : ce qui ne va pas, pourquoi (règle + source), correction
   proposée, niveau de confiance. Trois gravités : `info`, `attention`, `échec`. Une alerte peut
   être ignorée avec une justification écrite, qui est enregistrée.
5. **Indication, pas certification.** Toute pièce porteuse exige un essai physique (`test`) avant
   vente. Ne présente jamais un calcul comme une garantie.
6. **Actions physiques et sortantes** : `print` ne démarre jamais sans confirmation explicite dans
   la conversation ; `ship` ne publie rien ; une génération d'image payante (Replicate) n'est lancée
   qu'à la demande de l'utilisateur.
7. Réponds en **français**. Les artefacts sont en français ; les identifiants de règles restent en
   anglais.

## Où sont les données

Répertoire du skill : celui qui contient ce fichier (`<skill>`). Il contient `kb/` (règles,
matériaux, réglementation), `templates/` et `scripts/pf.py`.

**Mode Batchivo** — si des outils MCP de Batchivo sont disponibles (noms contenant `batchivo`) :
- l'atelier (imprimantes, bobines, AMS) se lit dans Batchivo ;
- chaque pièce est un modèle Batchivo (ou une idée, avant conversion) ; le dossier de conception
  (intention, risque, plan, paramètres, statut des étapes) y est enregistré ;
- les alertes de `check` deviennent des **notes épinglées** sur la pièce (position, normale, couche,
  source `preflight`, `rule_id`, gravité) ; chaque nouvelle géométrie devient une **version** ;
- calibrations et résultats d'essai sont enregistrés dans Batchivo.

**Mode local** — sinon, tout vit dans le dossier courant :

```
preflight/
├── atelier.yaml                 # profil d'atelier (modèle : <skill>/templates/atelier.yaml)
├── calibration.yaml             # jeux mesurés (écrit par learn)
├── history.jsonl                # impressions et résultats (écrit par learn)
└── work/<slug>/                 # une pièce
    ├── images/
    ├── intent.yaml  intent.md
    ├── risk.md
    ├── plan.md  params.yaml
    ├── check/  slice/  tests/
    ├── results.jsonl
    └── release/
```

`<slug>` : nom court de la pièce en minuscules avec tirets (ex. `crochet-velo`, `support-telephone`). Si la commande
ne nomme pas de pièce et qu'il n'y en a qu'une en cours, prends-la ; s'il y en a plusieurs, demande.

## Script

`python <skill>/scripts/pf.py <sous-commande>` (Python 3.10+, PyYAML ; jsonschema facultatif) :

| Sous-commande | Usage |
|---|---|
| `validate <intent.yaml>` | Vérifie le schéma, liste les `[À PRÉCISER]` et les valeurs encore `déduit`/`estimée` |
| `triage <intent.yaml> [--atelier A]` | Applique les règles : arrêts nets, matériaux éliminés, alertes, obligations |
| `rules [--tag T] [--id ID]` | Interroge la base de règles |
| `material <nom>` | Fiche matériau avec sources |
| `clearance --fit F [--printer P] [--material M] [--orientation O] [--atelier A]` | Jeu par côté, calibration de l'atelier d'abord |
| `bend --force-n F --length-mm L --width-mm B --height-mm H --strength-mpa S [--duration D] [--atelier A]` | Contrainte et marge d'une poutre console rectangulaire |
| `walls --nozzle N` | Épaisseurs de paroi en multiples de la largeur d'extrusion |

Le script renvoie du JSON ; cite ses résultats tels quels.

## `status`

Liste les pièces (Batchivo ou `preflight/work/`), et pour chacune : dernières étapes faites,
alertes ouvertes, et **la prochaine commande utile** avec la raison en une phrase. Si aucun
atelier n'existe, la prochaine commande est `init`.
