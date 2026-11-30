---
name: preflight
description: "Préflight : anticiper les problèmes de conception d'une pièce fonctionnelle imprimée en 3D (FDM) avant de l'imprimer, en partant de son usage réel. Commandes : init, intent, adopt, clarify, risk, plan, sketch, animate, concept, design, check, slice, simulate, print, test, learn, render, ship, quick, status. Utilise ce skill quand l'utilisateur lance /preflight, veut vérifier ou concevoir une pièce imprimée qui doit tenir une charge, s'emboîter, résister à la chaleur ou être vendue (Etsy, GPSR), part d'une photo, d'une idée ou d'un modèle existant (STL, STEP, 3MF, MakerWorld, Onshape, FreeCAD), demande le bon matériau, l'orientation, les jeux, le découpage ou les réglages Bambu d'une pièce, ou veut mettre un assemblage à l'épreuve en simulation physique (porter, balancer, lâcher, plier ; forces dans les liaisons, FEA)."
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
| `sketch` | [commands/sketch.md](commands/sketch.md) | Croquis 2D coté depuis `params.yaml`, **validé par l'utilisateur** avant toute 3D |
| `animate` | [commands/animate.md](commands/animate.md) | Animation d'usage du croquis validé (poser, porter, plier, étendre) avec le skill anatomy ; estimation et accord avant lancement (facultatif) |
| `design` | [commands/design.md](commands/design.md) | Script build123d conforme au plan et au croquis validé (facultatif) |
| `check` | [commands/check.md](commands/check.md) | Contrôles déterministes de la géométrie contre le plan et la machine |
| `slice` | [commands/slice.md](commands/slice.md) | Tranchage Bambu Studio en ligne de commande, orientation imposée, variantes |
| `simulate` | [commands/simulate.md](commands/simulate.md) | D'abord le test d'agencement (`scripts/assembly.py`, sans attendre la revue) : chaque pièce et chaque objet porté se pose et s'enlève par son geste, dans l'ordre de montage, quincaillerie comprise ([kb/assembly.md](kb/assembly.md)). Puis, après validation de la revue `check`, sur le modèle revu : course et butées dans Fusion (interférences), simulation physique (MuJoCo) des cas d'usage, vidéo par scénario ; forces dans les liaisons, charges qui tombent, pliage ; FEA des pièces critiques ; constats ajoutés à la revue |
| `concept` | [commands/concept.md](commands/concept.md) | Aperçu produit stylé pour le marché, **seulement après `check`, `simulate` et `slice` validés** (facultatif, payant) |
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
8. **Unités de la personne, pas de la machine.** Messages, planches de croquis, plan et rapports
   utilisent les unités d'affichage du profil d'atelier (`display` dans `atelier.yaml` : longueur,
   pointures, séparateur décimal) ; sans profil, **cm**, pointures **EU** et virgule décimale, puis
   demande à `init`. La valeur de référence d'une spécification technique garde son unité entre
   parenthèses (« plateau 25,6 × 25,6 cm (256 mm) », jeu « 0,02 cm (0,2 mm) », buse 0,4 mm). Les
   fichiers lus par les scripts et la CAO (`params.yaml`, `intent.yaml`, scripts) restent en **mm** ;
   la conversion se fait à l'affichage seulement. Une pointure lue dans une source dans un autre
   système est convertie et la source citée.
9. **La fonction avant l'image.** Les pièces se décident au croquis : pour chacune, la face posée
   à l'impression, sa place dans l'ordre de montage et le geste qui l'enlève
   ([kb/assembly.md](kb/assembly.md)). Les **aperçus** (images `concept`, planches de style de
   `design`, `render`) ne se font qu'une fois le modèle validé par `check` (revue acceptée),
   `simulate` (agencement et scénarios) et `slice` : une image part d'un modèle qui marche, et les
   problèmes de montage se règlent avant d'avoir coûté une image. Avant, seuls les visuels de
   contrôle sont permis (vues brutes, coupes de montage, vidéos de simulation).
10. **Erreurs connues.** Au début de `design`, `check` et `simulate`, relis
   [kb/pitfalls.md](kb/pitfalls.md). Toute nouvelle erreur y entre avec son garde-fou, de
   préférence un test ou un contrôle de script.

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

Outils MCP `batchivo` à utiliser (préfixe `mcp__batchivo__`) :

| Besoin | Outils |
|---|---|
| Atelier (`init`, `risk`) | `list_printers`, `get_printer`, `get_ams_slots`, `list_spools`, `export_atelier_calibrations` |
| Nouvelle pièce sans modèle (`intent`, `quick`) | `create_idea` (+ `upload_idea_image`, `add_idea_entry`), puis `start_design_brief(idea_id=…)` |
| Pièce existante (`adopt`) | `list_models` / `get_model` / `list_model_files` / `list_file_versions`, puis `start_design_brief(model_id=…)` |
| Dossier de conception (intent, risk, plan, params, étapes) | `get_design_brief`, `update_design_brief` (champs `intent_yaml`, `risk_md`, `triage`, `plan_md`, `params_yaml`, `steps`), `list_design_brief_revisions` |
| Idée → modèle | `convert_idea` |
| Croquis 2D (`sketch`) | `upload_idea_image` + `add_idea_entry` pour rattacher le PNG validé |
| Images IA (`concept`, `intent`, `render`) | `list_generation_capabilities`, `estimate_generation`, `upload_generation_input`, `start_generation`, `get_generation_job`, `get_generation_output`, `adopt_generation_output` (scope `genai` ; coût annoncé et accord avant chaque lancement ; méthode et coûts dans `kb/images-ia.md`) |
| Alertes de `check` | `add_typed_note` (source `preflight`, `rule_id`, gravité), `list_typed_notes`, `dismiss_note` (justification obligatoire) |
| Jeux (`plan`, `learn`) | `lookup_calibration`, `list_calibrations`, `record_calibration` (avec `provenance`) |
| Essais (`test`, `learn`) | `record_test_result`, `update_test_result`, `upload_test_result_photo`, `list_test_results` |
| Impressions (`learn`, `status`) | `list_print_jobs`, `get_print_job`, `list_print_sends` |

Limites connues du serveur MCP :
- **Pas de création de modèle ni d'envoi de fichier/version** : pour `adopt` sans modèle existant,
  pars d'une idée puis `convert_idea` ; pour `design`, écris le STEP dans
  `preflight/work/<slug>/` et demande à l'utilisateur de l'ajouter comme version du modèle dans
  l'application web (Batchivo local : http://localhost:5173).
- **Profil d'atelier hors machines** (pays, canaux de vente, licence CAO, `safety_policy`) : rien
  ne le stocke dans Batchivo ; écris seulement ces champs dans `preflight/atelier.yaml` (dossier
  ignoré par git). Imprimantes, buses, AMS et bobines restent lus dans Batchivo, jamais recopiés.
- La génération d'images exige une clé Replicate dans Batchivo (Réglages) ; sans elle,
  `start_generation` est refusé : dis-le et propose de passer directement à `design`.
- `print` exige le scope `print`, absent du jeton par défaut : sans lui, prépare le tranchage et
  laisse l'utilisateur lancer l'impression depuis l'application.
- Si un outil répond `Batchivo could not be reached`, le backend local n'est pas démarré
  (`cd backend && poetry run uvicorn app.main:app --reload --port 8001`) : dis-le et arrête-toi,
  ne bascule pas en mode local en silence.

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
    ├── codes.yaml               # nom et code de chaque sous-modèle, pièce, corps (kb/nomenclature.md)
    ├── check/  slice/  sim/  tests/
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

Simulation : `uv run --python 3.12 --with mujoco --with coacd --with gmsh --with scikit-fem --with trimesh
--with scipy --with pyyaml --with "build123d>=0.13,<0.14" --with "imageio[ffmpeg]" python <skill>/scripts/sim.py <build|mjcf|run|render|fea|fusion-script> sim.yaml`
(`run`, `render`, `fea` : seulement après validation de la revue `check`)

Agencement : `uv run --python 3.12 --with trimesh --with python-fcl --with numpy --with pyyaml --with scipy --with rtree python <skill>/scripts/assembly.py sim/assembly.yaml --out sim/out_assembly`. Chaque pièce est conçue pour son impression **et** pour son montage : face posée, ordre, geste de retrait écrits au `design` ([kb/assembly.md](kb/assembly.md)).

Nomenclature : `uv run --python 3.12 --with pyyaml --with numpy [--with "build123d>=0.13,<0.14"] python <skill>/scripts/codes.py <inventory|assign> …`. Chaque modèle conçu (`design`) ou adopté (`adopt`) reçoit un code par sous-modèle, pièce et corps (`kb/nomenclature.md`) ; l'utilisateur et l'agent s'y réfèrent partout (revue, rapports, notes).
(voir [commands/simulate.md](commands/simulate.md), modèle `templates/sim.yaml`).

Le script renvoie du JSON ; cite ses résultats tels quels.

## `status`

Liste les pièces (Batchivo ou `preflight/work/`), et pour chacune : dernières étapes faites,
alertes ouvertes, et **la prochaine commande utile** avec la raison en une phrase. Si aucun
atelier n'existe, la prochaine commande est `init`.
