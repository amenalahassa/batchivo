# Préflight Kit : architecture d'un outil d'anticipation pour pièces FDM fonctionnelles

Ce document transforme les conclusions du rapport « Problèmes conception impression 3D » (novembre 2026, dossier `modeling/fixing/reports/` du projet d'origine) en un outil utilisable. Il est implémenté par ce skill : les commandes `/pf.<x>` décrites ici s'appellent `/preflight <x>`. Le modèle est **Spec Kit** de GitHub : une suite de commandes qui produisent des artefacts versionnés, chacun servant d'entrée à l'étape suivante, avec des points de contrôle entre les étapes. Ici, la « spécification » est l'**intention d'usage** de la pièce, et l'« implémentation » est la pièce imprimée puis vendue.

Quatre choix structurent l'outil :

1. On part de préférence d'une **image** (photo du lieu d'usage, des pièces voisines, ou image d'inspiration générée), pas d'un texte seul.
2. On peut entrer à **n'importe quel stade** : idée, image, modèle existant ou modèle en cours de conception.
3. L'outil **pilote Bambu Studio et l'imprimante Bambu** : tranchage, disposition sur le plateau, réglages, envoi de l'impression.
4. **Batchivo est la mémoire** : imprimantes, bobines, modèles, versions, notes épinglées sur la pièce, impressions et coûts y sont stockés. Préflight ne duplique rien.

## 1. Le principe en une phrase

Le LLM **pose les questions, trie et explique** ; des scripts déterministes **calculent et vérifient** à partir d'une base de règles sourcée, du profil réel de l'atelier et des résultats des impressions passées. Aucun chiffre (jeu, épaisseur, température, marge) ne doit sortir de la tête du LLM : chaque chiffre renvoie à une règle identifiée, à une calibration mesurée ou à un calcul.

Ce découpage vient directement des résultats cités dans le rapport : un LLM seul choisit le bon matériau dans 37,5 % des cas, contre 90 % quand il est ancré dans des mesures et une base de connaissances (arXiv 2608.22128). Juger l'imprimabilité à partir d'images est biaisé (arXiv 2311.12668). Les LLM échouent aussi à identifier les faces d'appariement dans un assemblage (CADEngBench). Une image sert donc à **comprendre l'intention**, jamais à rendre un verdict.

## 2. Ce qu'on reprend de Spec Kit, et ce qu'on ne reprend pas

Batchivo utilise déjà Spec Kit (`.specify/`, skills `speckit-*`) : la logique de travail sera familière.

| Idée de Spec Kit | Transposition Préflight |
|---|---|
| `constitution.md` : principes fixés une fois par projet | Profil d'atelier : imprimantes, buses, bobines (lus dans Batchivo) + jeux calibrés, pays, canaux de vente, licence CAO |
| `/specify` : le *quoi*, sans le *comment* | `/pf.intent` : fonction, charges, environnement, interfaces, à partir d'images et de texte. Aucune géométrie |
| Marqueurs `[NEEDS CLARIFICATION]` + `/clarify` | Marqueurs `[À PRÉCISER]` ; `/pf.clarify` pose au plus 5 questions, **classées par impact sur le risque** |
| `/plan` : choix techniques | `/pf.plan` : matériau, orientation selon la charge, découpage, jeux, quincaillerie, règles DfAM, essais |
| `/checklist`, `/analyze` : cohérence entre artefacts | `/pf.check` : la géométrie réelle comparée au plan, puis au profil de la machine |
| `/implement` | La CAO reste celle de l'utilisateur ; Préflight reprend la main pour le tranchage et l'impression (`/pf.slice`, `/pf.print`) |
| Templates qui contraignent le LLM | Templates + schémas JSON validés par script : un artefact invalide bloque l'étape suivante |
| Agnostique de l'agent | Cœur en CLI Python + serveurs MCP ; commandes Claude Code en surcouche fine |
| Extensions et presets | Paquets de règles (`kb/`) par matériau, procédé ou marché (UE, Etsy) |

**À ne pas reprendre :** la lourdeur. Le reproche principal fait à Spec Kit est qu'il génère beaucoup de Markdown, même pour une petite modification. Une pièce de 20 g ne mérite pas sept fichiers. D'où un **mode express** (`/pf.quick`) et des étapes toutes facultatives et utiles seules (voir § 10).

## 3. Trois points d'entrée

```mermaid
flowchart LR
  idee[Idée / texte<br/>pain-point-scout] --> intent
  image[Image<br/>photo ou générée] --> intent
  modele[Modèle existant<br/>ou en cours] --> adopt
  intent[/pf.intent/] --> clarify[/pf.clarify/] --> risk[/pf.risk/]
  adopt[/pf.adopt/] --> clarify
  risk -- STOP ou autre procédé --> fin((abandon))
  risk --> plan[/pf.plan/] --> sketch[/pf.sketch<br/>croquis 2D coté/]
  sketch -- corrections --> sketch
  sketch -- validé, pièces et gestes de montage --> cao[[/pf.design build123d<br/>ou Onshape, FreeCAD, Adam, Zoo]]
  cao --> check[/pf.check/] -- échec --> cao
  check --> review{{revue check<br/>validée par l'opérateur}} --> slice[/pf.slice<br/>Bambu Studio CLI/] --> simulate[/pf.simulate<br/>agencement, MuJoCo, FEA, vidéos/] --> concept[/pf.concept + planches de style<br/>aperçus, après validation/] --> test[/pf.test<br/>liaison critique/] --> print[/pf.print<br/>confirmation humaine/]
  print --> learn[/pf.learn/] -- recalibre --> plan
  learn --> render[/pf.render<br/>Blender + Replicate/] --> ship[/pf.ship/]
  batchivo[(Batchivo<br/>mémoire)] <-.-> intent & adopt & check & slice & print & learn & render & ship
```

### 3.1 Partir d'une image (recommandé)

`/pf.intent` **demande d'abord une image**, puis le texte. Une photo dit en une seconde ce qu'un texte oublie : la forme du support existant, l'encombrement, l'emplacement de la charge, la présence d'un tableau de bord au soleil.

| Type d'image | Ce que l'outil en tire | Limite et parade |
|---|---|---|
| **Photo du lieu d'usage** (l'appuie-tête, le mur, le guidon) | Type de pièce, environnement (voiture, extérieur), direction probable de la charge, interfaces à prévoir | Hypothèses à confirmer : elles entrent dans `intent.yaml` avec le statut `déduit`, jamais `validé` |
| **Photo des pièces voisines avec une référence d'échelle** (carte bancaire, règle, grille imprimée) | Cotes approximatives des interfaces | Précision de l'ordre du millimètre : chaque cote est marquée `estimée` tant qu'elle n'est pas mesurée au pied à coulisse. `/pf.plan` refuse de fixer un jeu sur une cote estimée |
| **Image d'inspiration**, trouvée ou générée | Style, proportions, finition attendue | N'engage aucune géométrie fonctionnelle |
| **Image vers 3D** (TRELLIS, Hunyuan3D via Replicate, capacité `image_to_3d` de Batchivo) | Maillage pour une pièce **décorative**, ou volume de référence à importer dans la CAO. Tourne dans le cloud, donc sans GPU local | Pour une pièce fonctionnelle, le maillage généré n'est pas éditable proprement : il sert de gabarit, la pièce se redessine en paramétrique |
| **Croquis à main levée** | Topologie de la pièce, intention de découpage | Cotes à saisir à part |

Les images sont rattachées au modèle dans Batchivo (§ 6) et restent consultables à chaque itération.

### 3.2 Partir d'un modèle existant ou en cours : `/pf.adopt`

C'est le cas le plus fréquent en pratique : un modèle téléchargé à adapter, une pièce déjà dessinée qui casse, un projet à moitié fait.

| Source | Lecture | Particularité |
|---|---|---|
| STEP | build123d / OCP : faces, trous, corps, volumes | Meilleur cas : tous les contrôles s'appliquent |
| 3MF projet (Bambu Studio, Orca) | Maillage + réglages d'impression + orientation déjà choisis | Les réglages existants sont comparés au plan |
| STL / OBJ | trimesh : maillage seul | Contrôles réduits (pas de sémantique de trou ni de face), signalés comme tels |
| Lien MakerWorld, Printables, Thingiverse | Téléchargement + **lecture de la licence** | Contrôle immédiat : la licence permet-elle de vendre ? Etsy exige une conception originale depuis juin 2025, donc un modèle tiers ne peut au mieux servir que de point de départ |
| Projet en cours Onshape | **onshape-mcp** (API REST) : géométrie, variables, export STEP | Préflight lit et **réécrit les variables** à partir de `params.yaml` au lieu de proposer des corrections géométriques |
| Projet en cours FreeCAD | **freecad-mcp** (addon) : objets, paramètres, export STEP | Idem |
| Script build123d (dont ceux produits par `/pf.design`) | **build123d-mcp** : exécution, mesures, aperçus, export STEP | Cas le plus simple : le script est la source, versionnée dans `modeling/design/` |
| Fusion | Export STEP manuel | Pas d'API ouverte simple ; rappel de la limite de licence « usage personnel » |

`/pf.adopt` inverse le sens habituel : il **déduit des hypothèses d'intention** à partir de la géométrie (« crochet en porte-à-faux, section 6 × 8 mm, probablement porteur ») et les soumet à l'utilisateur. Une fois confirmées, le reste de la chaîne s'applique normalement. Le modèle devient une **version** dans Batchivo, ce qui permet de suivre les modifications suivantes.

## 4. Les commandes

| Commande | Entrée | Sortie | Ce qu'elle fait | Qui fait quoi |
|---|---|---|---|---|
| `/pf.init` | Batchivo (imprimantes, bobines) + dialogue | Profil d'atelier | Lit les imprimantes et bobines dans Batchivo ; complète avec ce qui manque : buses, calibrations, pays, canaux, licence CAO. Propose d'imprimer la grille de jeux si aucune calibration n'existe | Script : lecture Batchivo. LLM : dialogue |
| `/pf.intent` | **image(s) d'abord**, puis texte libre | `intent.md` + `intent.yaml` | Fonction ; charges (valeur, direction, **durée** : permanente, cyclique, choc) ; environnement ; interfaces et pièces voisines ; quantité ; canal de vente ; critères de réussite mesurables. Pose aussi la question **« faut-il l'imprimer ? »** | LLM (vision) : extraction et hypothèses. Script : validation du schéma |
| `/pf.adopt` | STEP, 3MF, STL, lien, projet CAO | `intent.yaml` (hypothèses) + version Batchivo | Voir § 3.2 : lecture, licence, intention déduite à confirmer | Script : géométrie, licence. LLM : hypothèses |
| `/pf.clarify` | `intent.yaml` | `intent.yaml` complété | Questions triées par risque | LLM |
| `/pf.risk` | intent + atelier + `kb/` | `risk.md` | Classe de risque, matériaux **éliminés** avec la raison, obligations de vente, **arrêt net** pour les catégories interdites (EPI, escalade, alimentaire revendiqué) | Script : moteur de règles. LLM : rédaction |
| `/pf.plan` | intent + risk + atelier | `plan.md` + `params.yaml` | Matériau ; orientation **par rapport à la charge** ; découpage et joints ; jeux **tirés de la calibration** ; parois en multiples de la largeur d'extrusion ; quincaillerie ; règles DfAM ; **calcul de marge à la main** ; éprouvettes. `params.yaml` est lisible par la CAO et sert de prompt contraint à Adam/Zoo | Script : règles + calculs. LLM : arbitrages |
| `/pf.design` (facultatif) | plan + `params.yaml` | script build123d + STEP + version Batchivo | Écrit ou met à jour un script build123d qui respecte le plan (jeux, parois, orientation, quincaillerie), avec le skill `cad` et build123d-mcp ; script versionné dans `modeling/design/<pièce>/`. Si l'utilisateur dessine lui-même, l'étape est sautée | LLM : code. Script : exécution, aperçus, export |
| `/pf.check` | STEP ou 3MF + plan | `check.md` + **notes épinglées dans Batchivo** | Contrôles déterministes ; chaque alerte est **placée sur la pièce** (position, normale, couche) sous forme de note Batchivo, avec id de règle et correction proposée | Script. LLM : synthèse |
| `/pf.slice` | géométrie validée + plan | `.gcode.3mf` + comparaison de variantes | Tranchage et disposition par la CLI Bambu Studio, réglages choisis selon le plan (§ 5) | Script |
| `/pf.print` | `.gcode.3mf` | travail d'impression Batchivo | Envoi à l'imprimante **après confirmation explicite** (§ 5) | Script + humain |
| `/pf.test` | plan + géométrie | éprouvettes + `tests.md` | Grille de jeux, **zone critique** seule, protocole d'essai (ex. 2× la charge pendant 24 h à 60 °C) | Script : coupes. LLM : protocole |
| `/pf.learn` | impressions terminées (Batchivo) + résultats saisis | calibration mise à jour | Recalibre les jeux par imprimante × filament × orientation ; résout ou reporte les notes ; enregistre les échecs | Script. LLM : saisie en langage naturel |
| `/pf.render` | géométrie finale + photos réelles | images de vente adoptées dans Batchivo | Deux sources complémentaires : **Blender MCP** rend la vraie géométrie (studio, vues techniques, éclaté, cotes), ce qui garantit une image fidèle ; **Replicate** (capacités Batchivo `product_photo_enhance`, `background_remove`, `lifestyle_scene`) améliore les photos de la pièce imprimée et la met en scène. Chaque image garde son origine (rendu, photo, IA) | Script : Blender, jobs Replicate. LLM : cadrage, scènes |
| `/pf.ship` | tous les artefacts | dossier de vente | Fiche technique, texte « informations de sécurité » GPSR, avertissements, contrôle des licences ; **le coût vient du moteur de prix de Batchivo** (spec 002) et de son conseiller d'emballage (specs 003/006) | Script : Batchivo. LLM : rédaction |
| `/pf.simulate` (agencement) | STEP ou STL par pièce + objets portés + `sim/assembly.yaml` (ordre, gestes, quincaillerie) | `sim/out_assembly/assembly.md`, `assembly.json`, constats « À décider » dans la revue | Collisions FCL le long de chaque geste, pièce mobile érodée de 0,1 mm ; directions libres ; montage contre les pièces posées, retrait dans l'ordre inverse ; pas de retournement pour une pièce amovible ; parties souples (`flex`) à vérifier | Script. LLM : gestes, synthèse |
| `/pf.simulate` | Revue `check` validée + STEP de l'assemblage (pose d'usage) + masses tranchées + `sim.yaml` | `sim/sim.md`, `results.json`, `fea.json`, `videos/*.mp4` + repères, constats dans la revue | Corps rigides et pivots détectés depuis la CAO ; scénarios porter / balancer / lâcher / plier (MuJoCo) ; FEA linéaire des pièces critiques sous le pic trouvé, résistance Z × facteur d'anisotropie ; désigne l'éprouvette de `/pf.test` | Script. LLM : configuration, synthèse |
| `/pf.quick` | image ou texte + STL | `quick.md` | Mode express : intent minimal + risk + check en une passe | Les deux |

## 5. Piloter Bambu Lab

**Oui, c'est possible**, avec une réserve importante sur l'envoi des impressions.

### Ce qui est faisable

| Action | Moyen | Statut |
|---|---|---|
| Trancher, orienter, disposer sur le plateau | **CLI Bambu Studio** : `--orient`, `--arrange 1`, `--load-settings "machine.json;process.json"`, `--load-filaments`, `--slice`, `--export-3mf` | Documenté officiellement (wiki Bambu Studio) ; tourne sans interface. Fonctionne sans toucher à l'imprimante |
| Choisir et ajuster les réglages | Fichiers JSON de process générés depuis le plan | Faisable ; un fil du forum signale que la CLI applique mal certains presets externes : passer par des JSON exportés |
| Suivre l'impression (progression, températures, AMS) | MQTT local | **Déjà implémenté dans Batchivo** (`bambu_mqtt.py`) |
| Pause, reprise, arrêt | MQTT | Déjà implémenté dans Batchivo |
| **Envoyer et lancer une impression** | Téléversement FTPS du `.gcode.3mf`, puis commande MQTT | **Manque dans Batchivo**. Possible en **mode Développeur**, ou via **Bambu Connect** |

### Le verrou : l'autorisation Bambu

Depuis 2025, le firmware Bambu exige une autorisation pour les commandes venant d'outils tiers. Deux voies :

| Voie | Avantages | Inconvénients |
|---|---|---|
| **Mode LAN + mode Développeur** | Contrôle complet en local (MQTT, FTP, caméra) ; c'est le mode que suppose le service MQTT de Batchivo | Plus d'accès cloud ni d'appli mobile à distance ; Bambu ne fournit pas de support pour ces intégrations ; un firmware futur pourrait le restreindre (aucune annonce en ce sens au 30 octobre 2026) |
| **Bambu Connect** (voie officielle) | Garde le cloud et le support | L'utilisateur confirme l'envoi dans Bambu Connect : pas d'envoi entièrement automatique |
| **Rien du tout** : Préflight produit le `.gcode.3mf`, l'utilisateur l'ouvre dans Bambu Studio | Zéro risque, zéro configuration | Un geste manuel par impression |

**Recommandation :** commencer par la troisième voie (le tranchage automatique apporte déjà l'essentiel), puis ajouter l'envoi direct dans Batchivo en mode Développeur. Des serveurs MCP open source font déjà le chemin complet tranchage → FTPS → MQTT (`bambu-printer-mcp`, GPL-2.0 ; `bambu-mcp`) : ils servent de **référence d'implémentation**, mais il vaut mieux étendre le service existant de Batchivo que d'ajouter un second canal vers la même imprimante.

### « Optimiser les réglages » : ce que ça veut dire ici

Pas d'ajustement au hasard. `/pf.slice` :

1. **fixe l'orientation imposée par le plan** (la charge ne doit pas tirer entre les couches) au lieu de laisser l'auto-orientation, qui n'optimise que les supports ;
2. génère quelques **variantes bornées par les règles** (nombre de parois, remplissage, hauteur de couche, supports) ;
3. tranche chaque variante et compare **temps, matière et volume de supports** donnés par le slicer ;
4. retient la variante qui respecte les contraintes de résistance du plan au moindre coût, et **explique le choix**.

Le slicer ne prédit pas la résistance : celle-ci vient des règles (plus de parois vaut mieux que plus de remplissage pour une pièce en flexion) et des essais. La disposition sur le plateau tient compte du nombre d'exemplaires et des emplacements AMS déjà connus de Batchivo.

### Garde-fou

Lancer une impression est une action physique : plateau encombré, mauvaise bobine, pièce restée en place. **`/pf.print` ne démarre jamais sans confirmation explicite**, après avoir affiché le fichier, la bobine attendue dans chaque emplacement AMS et, si la caméra est accessible, une image du plateau.

## 6. Stockage et itérations : Batchivo

Batchivo contient déjà presque tout ce qu'il faut pour servir de mémoire. Préflight **lit et écrit dans Batchivo** ; les fichiers locaux ne sont qu'une copie de travail.

### Ce qui existe déjà et sert directement

| Besoin de Préflight | Entité Batchivo existante | Usage |
|---|---|---|
| Profil d'atelier : machines | `Printer`, `PrinterConnection` | Lu par `/pf.init` |
| Profil d'atelier : filaments | `Spool`, `Material`, `FilamentType`, `AmsSlotMapping` | Matériaux disponibles, bobine par emplacement AMS |
| Projet de pièce | `Model`, `ModelComponent` | Un produit Préflight = un modèle |
| **Itérations** | `ModelFileVersion` (séquence, libellé, « ce qui a changé », version active) | Chaque passage de `/pf.check` ou `/pf.adopt` sur une nouvelle géométrie = une version |
| **Notes situées sur la pièce** | `ModelFileNote` : position, normale, **couche**, statut ouvert/résolu, **report d'une version à la suivante** | Les alertes de `/pf.check` et les observations après impression deviennent des notes épinglées, résolues ou reportées à la version suivante |
| Réglages d'impression | `ModelPrinterConfig` (pièces par plateau, temps, poids, températures, couche, remplissage, supports, `slicer_settings`) | Résultat de `/pf.slice` |
| Impressions | `PrintJob`, `ProductionRun`, `ProductionRunPlate` (avec analyse d'écart) | Matière première de `/pf.learn` |
| Coût et vente | `ProductPricing`, moteur de prix, emballage, `SalesChannel`, `FeeRule` | `/pf.ship` |
| Images | `ProductImage` | Point de départ du rattachement des images d'intention |
| Imprimante Bambu | `bambu_mqtt.py`, API `printer_bambu` | Suivi, pause, reprise, arrêt |

### Ce qui manque, à construire dans la deuxième partie

| Manque | Proposition |
|---|---|
| **Serveur MCP Batchivo** | Exposer en lecture/écriture : modèles, versions, notes, imprimantes, bobines, configs, travaux d'impression, prix. C'est la condition pour que Préflight fonctionne |
| Dossier de conception | Entité `DesignBrief` liée au modèle : `intent.yaml`, `risk.md`, `plan.md`, `params.yaml`, images d'intention, statut de chaque étape |
| Notes typées | Ajouter à `ModelFileNote` : `source` (humain / préflight / impression), `rule_id`, `severity`, `measured_value` — sans casser l'usage manuel actuel |
| Calibration | Entité `Calibration` : imprimante × filament × orientation × type d'ajustement → jeu mesuré, date, éprouvette d'origine |
| Résultats d'essai | Résultat structuré lié au `PrintJob` : réussite, mesure, mode de rupture, photo |
| Envoi d'impression Bambu | Téléversement FTPS + commande de lancement dans `bambu_mqtt.py`, avec le garde-fou du § 5 |

### Fichiers locaux

```
preflight/
├── kb/                          # base de connaissances = données, pas de code (versionnée en git)
│   ├── rules/*.yaml
│   ├── materials/*.yaml
│   ├── regulations/*.yaml
│   └── images-ia.md             # prompts précis, photo guidée, composition, coûts
├── work/assets_objets/          # bibliothèque d'objets détourés (asset_id Batchivo), partagée
└── work/<model-id>/             # copie de travail, synchronisée avec Batchivo
    ├── intent.yaml, risk.md, plan.md, params.yaml
    ├── images/
    ├── check/                   # rapports, captures, sortie du slicer
    └── slice/                   # variantes .gcode.3mf
```

La base de règles reste dans des fichiers versionnés : elle est partagée entre ateliers, alors que Batchivo contient les données propres à l'atelier.

## 7. Format d'une règle

Le rapport montre que les sources se contredisent (jeux de print-in-place, chanfrein des inserts, recuit). La base doit donc **porter la contradiction** au lieu de la masquer :

```yaml
id: fit.slide.clearance
applies_to: {interface: slide, process: fdm}
value: {per_side_mm: [0.15, 0.30], default: 0.20}
override_by: batchivo.calibration[fit=slide]   # la mesure locale gagne toujours
confidence: medium
verified: 2026-11
sources:
  - {url: https://www.sovol3d.com/blogs/news/fdm-3d-printing-tolerances-clearances-how-to-design-parts-that-fit, says: "0.2 mm par côté"}
  - {url: https://www.snapmaker.com/blog/3d-printing-tolerances, says: "0.3–0.5 mm print-in-place"}
contradictions: "Print-in-place : Bambu forum (plus serré) contre UF makerspace (plus large)"
fix: "Imprimer la grille de jeux /pf.test et laisser /pf.learn fixer la valeur"
```

Ordre de priorité d'une valeur : **mesure de l'atelier > règle de la base > défaut prudent**. Une valeur sans source n'entre pas dans la base.

## 8. Architecture technique

| Couche | Rôle | Briques existantes réutilisées |
|---|---|---|
| **Base de connaissances** (`kb/`) | Règles, matériaux, réglementation, en YAML versionné | Chiffres déjà sourcés dans le rapport et les notes de recherche |
| **Moteur** (`pfk`, CLI Python) | Validation des schémas, moteur de règles, calculs, rapports | pydantic / JSON Schema |
| ↳ images | Extraction d'hypothèses, cotes à partir d'une référence d'échelle | Vision du LLM ; OpenCV pour la mise à l'échelle |
| ↳ géométrie | STEP (faces, trous, corps, distances), maillage, lecture de projets CAO | **build123d-mcp** ; trimesh / manifold3d ; **onshape-mcp** ; **freecad-mcp** |
| ↳ conception | Script build123d généré à partir du plan | Skill **`cad`** (earthtojake/text-to-cad) + build123d-mcp |
| ↳ rendu | Images de vente fidèles à la géométrie | **Blender MCP** (le script `vase_mais_blender` sert de modèle de scène) |
| ↳ IA générative | Image concept, retouche, mise en scène, image vers 3D | Capacités de Batchivo (feature 008, Replicate), appelées par son serveur MCP |
| ↳ tranchage | Orientation imposée, disposition, variantes, temps, matière, supports | **CLI Bambu Studio** ; CLI OrcaSlicer (quasi identique) en option |
| ↳ mécanique | Marge en flexion/traction avec propriétés en Z | Calculs analytiques ; **CalculiX MCP** (ou radia-mcp) plus tard, toujours avec la résistance en Z ; fdm-dfm-tool en alternative |
| ↳ éprouvettes | Grilles de jeux, coupe de la zone critique | build123d |
| **Batchivo** | Mémoire : atelier, modèles, versions, notes, impressions, prix, envoi à l'imprimante | API FastAPI existante + **serveur MCP à créer** |
| **Interface agent** | Serveur MCP Préflight (moteur) + serveur MCP Batchivo (données) | Même format que build123d-mcp ou bambu-printer-mcp |
| **Surcouche Claude Code** | Commandes `/pf.*` = templates + appels MCP, dans un skill | Format des skills existants (`pain-point-scout`, `speckit-*`) |

Tout tourne sur CPU. La machine n'a pas de GPU NVIDIA ; aucun calcul prévu n'en a besoin. La génération image vers 3D passe par Replicate (TRELLIS, Hunyuan3D), via Batchivo.

### Briques externes retenues

Issues du [Répertoire IA pour le design 3D / CAO](https://claude.ai/artifact/8Ng2g6D6j6CkaPMhS9nJso). Les projets communautaires sont jeunes : vérifier activité, licence et code avant installation, et figer la version installée.

| Brique | Étapes Préflight | Rôle | Installation | Licence |
|---|---|---|---|---|
| [build123d-mcp](https://github.com/pzfreo/build123d-mcp) | `/pf.adopt`, `/pf.design`, `/pf.check`, `/pf.test` | Exécute les scripts, mesure, contrôle l'imprimabilité, exporte STEP/STL | Serveur MCP local (Python) | à vérifier |
| Skill `cad` ([earthtojake/text-to-cad](https://github.com/earthtojake/text-to-cad)) | `/pf.design` | Méthode de génération, inspection et validation build123d | `claude plugin marketplace add earthtojake/text-to-cad` puis `claude plugin install cad@text-to-cad` | MIT |
| [onshape-mcp](https://github.com/hedless/onshape-mcp) | `/pf.adopt`, `/pf.design` | Lire et réécrire un projet Onshape (variables, export) | Serveur MCP + clés API Onshape | à vérifier |
| [freecad-mcp](https://mcpservers.org/fr/servers/github-com-neka-nat-freecad-mcp) | `/pf.adopt`, `/pf.design` | Piloter FreeCAD par un addon | Addon FreeCAD + serveur MCP | à vérifier |
| [Blender MCP](https://github.com/ahujasid/blender-mcp) | `/pf.render` | Rendus de vente fidèles à la géométrie | Addon Blender + serveur MCP | MIT |
| trimesh, manifold3d | `/pf.adopt`, `/pf.check` | Santé et réparation de maillage (STL, modèles téléchargés) | `pip` | MIT / Apache-2.0 |
| [CalculiX MCP](https://mcpservers.org/servers/github-com-cai-aa-cae-agent-hub-tree-main-mcp-calculix) | v0.5 | Éléments finis avec propriétés en Z | Serveur MCP + CalculiX | à vérifier |
| Replicate, via le serveur MCP de Batchivo (features 008 et 010) | `/pf.intent`, `/pf.render` | Image concept, retouche, mise en scène, image vers 3D | Clé Replicate dans les réglages Batchivo | — |
| [mcp-3D-printer-server](https://mcpservers.org/servers/DMontgomery40/mcp-3D-printer-server) | — | **Référence seulement** pour l'envoi Bambu (feature 011) : on étend le service de Batchivo au lieu d'ouvrir un second canal | Non installé | GPL-2.0 |

Écartés : Meshy (redondant avec Replicate), Hunyuan3D et TRELLIS en local (GPU NVIDIA requis), Rhino, SolidWorks, Maya, KiCad, moteurs de jeu, outils de design 2D (Replicate et Blender couvrent les visuels).

**Licences des briques :** fdm-dfm-tool est sous AGPL, `bambu-printer-mcp` sous GPL-2.0. Les appeler comme processus séparés ne pose pas de problème ; en copier le code dans Préflight ou Batchivo (sous licence MIT) imposerait leur licence. Les lire comme référence et réécrire est la bonne approche.

## 9. Comment l'outil s'insère dans l'existant

| En amont / en aval | Outil existant | Ce que Préflight lui apporte | Ce qu'il en reçoit |
|---|---|---|---|
| Idée | `pain-point-scout` | Un tri « vendable et sûr » de chaque idée | Le besoin et les plaintes réelles → premier jet de `intent.md` |
| Images | Photos ; Replicate via Batchivo (image concept, image vers 3D) | Un cadre : ce que l'image prouve et ce qu'elle ne prouve pas | Contexte d'usage, cotes estimées, gabarit 3D |
| Rendu et visuels de vente | Blender MCP ; Replicate via Batchivo | La géométrie finale et le cadrage des vues | Rendus fidèles, photos améliorées, mises en scène |
| Modèles existants | MakerWorld, Printables, fichiers locaux | Contrôle de licence et vérification fonctionnelle | Géométrie de départ |
| Conception | build123d (skill `cad` + build123d-mcp), Onshape (onshape-mcp), FreeCAD (freecad-mcp), Fusion (export) | `params.yaml` prêt à injecter, variables réécrites, notes situées sur la pièce | Le STEP à vérifier |
| Génération IA de CAO | Adam, Zoo | Un prompt **contraint** par le plan | La géométrie |
| Vérification de maillage | Blender 3D Print Toolbox, FabTally, Meshy | Rien : ils restent en complément | Le verdict étanche/manifold |
| Tranchage | **Bambu Studio** (CLI), OrcaSlicer | Orientation et réglages justifiés par la charge | Temps, matière, supports |
| Imprimante | **Bambu Lab**, via Batchivo | Fichier prêt et vérifié | État, fin d'impression, erreurs |
| Gestion d'atelier et vente | **Batchivo** | Dossier de conception, calibrations, résultats d'essai | Tout le reste |

## 10. Ce qui rend l'outil réellement utile

1. **Utile dès la première commande, sans CAO.** Une photo et `/pf.intent` + `/pf.risk` attrapent déjà les erreurs les plus chères (PLA en voiture, ASA debout en flexion, jouet sans EN 71, Fusion gratuit pour un produit vendu).
2. **Entrer là où on en est.** Idée, image, modèle téléchargé ou projet en cours : `/pf.adopt` évite de recommencer à zéro.
3. **Chaque alerte est actionnable et située.** Ce qui ne va pas, pourquoi (règle + source), correction proposée, niveau de confiance, **et l'endroit sur la pièce** grâce aux notes épinglées de Batchivo.
4. **Peu de faux positifs.** Trois niveaux de gravité ; toute alerte peut être ignorée avec une justification enregistrée, qui sert ensuite de donnée.
5. **La mesure locale gagne.** Les jeux calibrés sur les imprimantes de l'atelier remplacent progressivement les valeurs génériques. C'est l'avantage que ni Adam, ni Zoo, ni les slicers n'ont.
6. **De la conception au plateau sans ressaisie.** Le plan fixe l'orientation et les réglages, `/pf.slice` les applique, `/pf.print` envoie, Batchivo enregistre, `/pf.learn` corrige.
7. **Tester petit avant d'imprimer gros**, avec `/pf.test`.
8. **Mesurer l'utilité** dans Batchivo : impressions par pièce jusqu'à la version vendable (référence du rapport : 2 à 5, jusqu'à 15), filament perdu, temps entre l'idée et l'annonce, retours clients.

## 11. Limites assumées

| Limite | Conséquence | Parade |
|---|---|---|
| Mécanique grossière : pas de fluage ni de fatigue fiables | Le calcul ne garantit rien | Coefficients de sécurité selon la durée de charge, **essai physique obligatoire** pour toute pièce porteuse, mention « indication, pas certification » |
| Cotes tirées d'une photo approximatives | Un jeu calculé sur une cote estimée est faux | Statut `estimée` ; `/pf.plan` exige une mesure pour toute interface ajustée |
| La vision du LLM juge mal l'imprimabilité | Fausse confiance si l'image sert de verdict | L'image n'alimente que l'intention ; les verdicts viennent des contrôles géométriques |
| L'intention dépend des réponses de l'utilisateur | Une charge oubliée n'est pas vérifiée | `/pf.clarify` guidé par des listes types par catégorie de produit |
| Les LLM identifient mal les faces d'appariement | Contrôle des jeux peu fiable si on le devine | L'utilisateur **nomme** ses interfaces dans la CAO (ex. `fit-slide-phone`) |
| Maillage seul (STL, modèle téléchargé) | `/pf.check` limité | Préférer STEP ; contrôles réduits signalés comme tels |
| Envoi Bambu dépendant du mode Développeur | Perte du cloud ; un firmware peut restreindre | Le tranchage reste utile sans envoi ; Bambu Connect en repli |
| La CLI Bambu Studio évolue d'une version à l'autre | Un tranchage automatique peut casser après une mise à jour | Version de Bambu Studio figée dans le profil d'atelier ; test de non-régression sur une pièce de référence |
| Réglementation : informative, pas un avis juridique ; aucune source française (DGCCRF) trouvée | Fausse assurance | Formulations prudentes, renvoi aux textes, date de vérification sur chaque règle |
| Entretien de la base de règles | Les règles vieillissent | Champ `verified`, alerte au-delà de 12 mois |
| Calibration = imprimer des éprouvettes | Friction au démarrage | Valeurs prudentes tant qu'aucune mesure n'existe, éprouvettes courtes (< 1 h) |
| Bambu Lab pourrait intégrer l'équivalent | Concurrence directe | Rester ouvert (multi-slicer, multi-CAO) et miser sur l'historique propre à l'atelier |
| Serveurs MCP communautaires jeunes (build123d, Onshape, FreeCAD, Blender) | Abandon, faille ou changement d'interface | Version figée, lecture du code avant installation, chaque brique remplaçable derrière le moteur `pfk` |
| Image générée prise pour une photo du produit | Annonce trompeuse | Origine enregistrée sur chaque image ; une image de vente vient d'une photo ou d'un rendu de la vraie géométrie, jamais d'une image concept |

## 12. Feuille de route

| Phase | Contenu | Critère de fin |
|---|---|---|
| **0. Batchivo** (deuxième partie, avant toute utilisation) | Serveur MCP Batchivo ; `DesignBrief` ; notes typées ; `Calibration` ; résultats d'essai ; rattachement des images | Un agent lit l'atelier et écrit une version + des notes situées sur un modèle de test |
| **v0.1** | Profil d'atelier lu dans Batchivo, `/pf.intent` (images + texte), `/pf.adopt` (STEP, STL, script build123d via build123d-mcp), `/pf.clarify`, `/pf.risk`, ~30 règles | Une pièce de référence (ex. un porte-sac de voiture), partie d'une photo, obtient un choix de matériau justifié et enregistré dans Batchivo |
| **v0.2** | `/pf.plan` + calcul de flexion ; `/pf.design` (skill `cad` + build123d-mcp) ; `/pf.check` sur STEP avec notes épinglées ; `/pf.adopt` étendu à Onshape et FreeCAD (onshape-mcp, freecad-mcp) | Le STEP de la pièce de référence, généré ou dessiné, est vérifié ; les alertes apparaissent sur la pièce dans Batchivo |
| **v0.3** | `/pf.slice` : CLI Bambu Studio, orientation imposée, variantes, résultat dans `ModelPrinterConfig` | Un `.gcode.3mf` justifié est produit sans ouvrir Bambu Studio |
| **v0.4** | `/pf.print` : envoi FTPS + MQTT dans Batchivo, garde-fou ; `/pf.test` ; `/pf.learn` | Le deuxième produit demande moins d'impressions que le premier |
| **v0.5** | `/pf.render` (Blender MCP + Replicate) ; `/pf.ship` branché sur le moteur de prix et l'emballage de Batchivo ; `/pf.quick` ; CalculiX MCP en option | Dossier de vente complet pour une référence Etsy, avec ses images |

## Sources complémentaires

- Spec Kit : [site officiel](https://github.github.com/spec-kit/), [module Microsoft Learn](https://learn.microsoft.com/en-us/training/modules/spec-driven-development-github-spec-kit-enterprise-developers/3-examine-github-spec-kit)
- Bambu Studio en ligne de commande : [wiki officiel](https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage), [référence Printago](https://printago.io/blog/bambu-studio-cli-reference), [presets externes mal appliqués](https://forum.bambulab.com/t/cli-cannot-apply-external-presets/197842)
- OrcaSlicer en ligne de commande : [CLI Mode](https://www.orcaslicer.com/wiki/cli/cli_mode), [CLI Actions](https://www.orcaslicer.com/wiki/cli/cli_actions)
- Autorisation Bambu et mode Développeur : [All3DP](https://all3dp.com/4/bambu-lab-responds-to-security-update-controversy-promises-developer-mode/), [Rackrew, mis à jour le 30/10/2026](https://rackrew.com/handbook/bambu-lan-only-developer-mode), [CloudsPress](https://www.cloudspress.com/bambu-labs-2025-firmware-update-added-mandatory-authorization-checks-what-x1-orcaslicer-lan-and-home-assistant-users-need-to-know/), [OrcaSlicer via Bambu Connect](https://7items.com/3d-printing/run-orcaslicer-on-your-bambu-printer-with-the-connect-plugin/)
- Serveurs MCP Bambu (référence d'implémentation) : [bambu-printer-mcp](https://glama.ai/mcp/servers/rowbotik/bambu-printer-mcp), [bambu-mcp](https://github.com/schwarztim/bambu-mcp), [mcp-3D-printer-server](https://mcpservers.org/fr/servers/DMontgomery40/mcp-3D-printer-server)
- [fabprint](https://pypi.org/project/fabprint/0.1.70/) : pipeline headless orientation, disposition, tranchage
- Les autres sources (fdm-dfm-tool, arXiv 2608.22128, CADEngBench, MakerLab/Aimia, MCP de vérification) sont dans le rapport et dans `research_notes/`.
