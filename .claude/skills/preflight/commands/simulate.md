# /preflight simulate — mise à l'épreuve physique simulée

But : avant de dépenser du filament, faire **vivre** l'assemblage dans ses cas d'usage réels (plier,
porter, balancer, lâcher). On en tire les forces dans chaque liaison, on voit ce qui tombe ou se
bloque, puis on vérifie les pièces critiques sous ces forces. Ce n'est pas une certification : le
résultat sert à **cibler** les éprouvettes de `test`, pas à les remplacer.

## Quand l'utiliser

- Assemblage articulé (pivots, ciseaux, impression en place), pièce qui porte une charge mobile,
  ou contenant d'où une charge peut tomber.
- Après `check` : géométrie en STEP, solides séparés. Après `slice` : masses réelles.
- Pour une pièce simple sans liaison, `pf.py bend` suffit.

## Tous les usages, pas seulement les objets portés

Meuble posé (`standing`) : chaque scénario s'arrête `after_tip_s` (0,3 s) après que le corps
`tilt_body` dépasse `tip_deg` (30° par défaut) ; `tipped` et `tipped_t` le disent. Après, le
meuble couché n'est plus physique avec des enveloppes convexes. Charge lâchée au-dessus de sa
place : `drop_mm` sur la charge, sa chute n'est pas comptée comme une perte.

Un scénario combine des **actions** sur un produit **monté** d'une certaine façon. Aucun usage n'est
hors champ : on le décrit avec ces briques.

| Monté | Clé de `sim.yaml` | Exemples |
|---|---|---|
| Tenu à la main | `grip` (défaut) | porteur, sac, outil |
| Posé au sol, contre un mur ou non | `standing: true`, `wall: {point_mm, normal}` | meuble, étagère, support, rack |
| Vissé au mur ou au sol | `fixed: [{body}]` (soudé au monde) | patère, étagère murale, support d'écran |
| Tenu par endroits pendant un geste | `holds` | pliage à deux mains |

| Action | Clé | Ce qu'on lit |
|---|---|---|
| Main qui tient, balance, lâche | noms `porter`, `balancer`, `lacher` | force à la prise, pics par pivot, charges perdues |
| Poussée ou traction sur n'importe quelle pièce, à un point donné | `push: [{body, dir, force_n, point_mm, start_s, ramp_s}]` | réaction, basculement |
| Main qui tire à vitesse donnée (tiroir, barque, porte) | `push` + `speed_mm_s` (force plafonnée à `force_n`) | choc en butée |
| Coulisse ou tiroir avec butées | `sliders: [{body, parent, axis, range_mm}]` | course réelle, force en butée (`stop_peak_n`) |
| Pivot, charnière | détecté au `build` (jeu coaxial) | pics par pivot, pliage |
| Charges posées, versées ou lâchées | `payloads` (+ hauteur), `record_from_start` | contacts charge→pièce→cadre, pertes |
| Charge logée (eau, téléphone) | `attached_masses` | masse et centre de gravité réels |
| Plusieurs actions à la suite | plusieurs `push` avec `start_s` | ouvrir puis charger, tirer puis accrocher |

Lu dans **tous** les scénarios :
- `contact_peak_n` : force normale entre chaque paire de pièces, et avec le sol et le mur. C'est le
  chemin des efforts, par exemple botte → latte → traverse → sol.
- `tilt_max_deg` : inclinaison du cadre (`tilt_body`). Au-delà de quelques degrés, le produit
  bascule.
- `sliders` : la course réelle et le choc en butée de chaque coulisse.
- `fold_distance_mm`, si `fold_measure` est donné.

Les valeurs d'essai viennent d'une norme quand il en existe une, citée en `policy`. Par exemple,
ASTM F2057-23 pour le basculement d'un meuble de rangement : 10 lbf horizontaux en haut, 60 lb
sur l'élément ouvert.

## Prérequis

- Relis [`kb/pitfalls.md`](../kb/pitfalls.md) (erreurs déjà faites et leurs garde-fous).

- **Revue `check` validée par l'opérateur.** On ne simule pas une conception dont les constats
  bloquants et hauts ne sont pas tranchés : la simulation porterait sur une CAO qui va changer.
  - Lire la revue dans Batchivo (`get_preflight_review_feedback`) : chaque constat bloquant ou
    haut est accepté, rejeté ou a reçu une réponse. Sinon, l'opérateur dit explicitement de
    passer outre.
  - Alors seulement, écrire dans `sim.yaml` :
    `check: {review_id, validated: true, validated_on, by}`.
  - `build` et `mjcf` (préparation) restent permis. `run`, `render` et `fea` refusent de tourner
    sans cette validation.
- STEP de l'assemblage **dans la pose d'usage** (ouvert, déplié). Si la source est Fusion, l'exporter
  soi-même via le MCP Fusion. Un paramètre d'angle (ex. « Mouvement angle ») se règle pour l'export,
  puis on remet sa valeur d'origine sans enregistrer. Une CAO à mi-course donne des contacts faux,
  par exemple un plateau qui traverse un longeron.
- `slice` fait, pour la masse réelle : `mass_factor` = grammes tranchés / (volume × densité).
- Outils, installés à la volée par `uv` : `mujoco`, `coacd`, `gmsh`, `scikit-fem`, `trimesh`,
  `build123d`, `imageio[ffmpeg]` (vidéos). Pas de GPU. CalculiX est inutile : le calcul linéaire se fait avec scikit-fem.

## Valider le plan de simulation avec l'utilisateur (avant tout calcul)

Demande d'abord ce qu'il faut simuler, puis fais valider ce que tu comptes faire. Ne lance rien
avant son accord.

1. **Ce qu'il faut simuler.** Quels gestes et cas d'usage (plier, porter, balancer, lâcher,
   charger…) ? Quelles charges ? Quelles pièces inquiètent l'utilisateur ? Tu peux **suggérer**
   des scénarios tirés de `intent.yaml`, des constats de `check` et des liaisons du modèle. Pour
   chacun, donne la raison. Pour un produit pliable ou modulaire, propose toujours : le pliage
   réaliste jusqu'à la butée, le rangement (replié, avec et sans modules) et la mise en place et
   le retrait de chaque pièce amovible (vidéos de montage).
2. **Le plan proposé**, en une liste courte :
   - scénarios, avec la charge et le mouvement de chacun ;
   - variantes (telle quelle, corrigée) ;
   - pièces passées en FEA ;
   - valeurs supposées à confirmer (masses, amplitudes, hauteur de chute), marquées
     `[À PRÉCISER]`.
3. **Les limites**, dites franchement quand elles touchent les scénarios retenus :
   - corps rigides : pas de flexion dans MuJoCo, la FEA est linéaire et isotrope (l'impression
     est anisotrope, `str.fea.isotropic`) ;
   - enveloppes convexes approximatives (contacts gonflés) ;
   - pas de fluage ni de fatigue ;
   - les contacts cadre-cadre ne sont vus que par le balayage Fusion ;
   - les chocs dépendent du pas de temps.
   Le résultat cible les éprouvettes de `test`, il ne les remplace pas.

L'utilisateur valide, retire ou ajoute des scénarios. Note le plan validé dans `sim.yaml`
(`scenarios`) et en tête de `sim.md`.

## Étapes

0. **Agencement : les pièces se montent-elles ?** ([`kb/assembly.md`](../kb/assembly.md)) Ce
   test passe toujours en premier. Il ne demande pas la validation de `check`, parce que c'est
   lui qui trouve les blocages de montage que `check` ne voit pas.
   - Écris `sim/assembly.yaml`, ou reprends celui écrit au `design`. Il contient :
     - l'ordre de montage (`sequence`), avec le contenu porté (téléphone, boîte, gourde…) en
       maillages à coins arrondis ;
     - la quincaillerie (`hardware` : têtes de vis, écrous) ;
     - pour chaque pièce amovible, son geste de retrait (`gesture` en clair, `path` en
       translations et rotations).
   - Lance :
     ```
     uv run --python 3.12 --with trimesh --with python-fcl --with numpy --with pyyaml --with scipy \
       --with rtree --with mujoco --with "imageio[ffmpeg]" python <skill>/scripts/assembly.py \
       sim/assembly.yaml --out sim/out_assembly --video sim/out_assembly/videos
     ```
   - `--video` filme chaque pièce amovible : elle se pose (le geste à l'envers), reste en place,
     puis s'enlève. Ces vidéos vont dans la revue (variante « montage ») : l'opérateur voit la
     mise en place et le retrait du plateau et de chaque module, pas seulement un verdict.
   - Ce que le test vérifie :
     - aucune pièce n'est en interférence une fois montée ;
     - chaque geste passe au montage, contre les pièces déjà posées ;
     - chaque geste passe au retrait, en démontant dans l'ordre inverse ;
     - aucune pièce amovible ne demande de retourner le produit.
   - Lis aussi les **directions libres** : une pièce sans direction libre et sans geste est
     piégée.
   - Chaque bloquant devient un constat « À décider » dans la revue, avec la pièce touchée, le
     geste et les options. On corrige la CAO, puis on relance le test avant les scénarios
     physiques.
   - Un clip qui passe en pliant (`flex`) reste « à vérifier » : sa flexion se vérifie au calcul
     de `kb/assembly.md`, ou avec une éprouvette.
   - Un cran (petite bosse qui clique) se déclare `flex: [pièce]` avec `flex_max_mm` : au-delà de
     cette profondeur, le contact redevient un blocage, ce qui garde le test des crochets de la
     même pièce.
   - Une version alternative (autre accroche) a son propre `assembly_<variante>.yaml`.
1. **Configuration** : copier `<skill>/templates/sim.yaml` dans `work/<slug>/sim/sim.yaml`.
   - Chaque valeur porte sa provenance (`observed`, `measured`, `policy` ou `assumed`) et sa
     source.
   - **Charges utiles** : masses réelles pesées par l'utilisateur, ou fiche fabricant citée.
     Sinon `assumed` avec `[À PRÉCISER]` dans le rapport.
   - **Frottement** : `friction` (PLA statique 0,12–0,38, source dans le modèle).
2. **Construction** : `sim.py build sim.yaml`.
   - Les solides qui se touchent (< `fuse_distance_mm`) deviennent un seul corps : c'est ce que
     donnera l'impression.
   - Les paires coaxiales séparées par un jeu (≤ `pivot_gap_max_mm`) deviennent des pivots, avec
     deux ancrages sur l'axe.
   - Chaque corps est décomposé en enveloppes convexes (CoACD) et reçoit masse et inertie.
   - **Lire la liste des corps et des pivots** : un pivot manquant ou un corps anormalement gros
     (des pièces mobiles soudées) est déjà un constat de conception. Le noter avant de corriger.
3. **Course et butées dans Fusion** (si la source est Fusion et qu'un paramètre ou une liaison
   pilote le mouvement). MuJoCo ignore les contacts entre pièces du cadre, donc Fusion les
   vérifie sur la vraie géométrie B-rep.
   - Remplir `fusion: {parameter, unit, values, use_value, min_interference_mm3}` dans
     `sim.yaml`, par exemple `A1`, de 0 à 70° par pas de 5, pose d'usage 0.
   - `sim.py fusion-script sim.yaml` écrit `<out>/fusion_sweep.py`. Passer ce texte au MCP Fusion
     (`fusion_mcp_execute`, `featureType: script`).
     - À chaque pas, le script recalcule la conception et lance l'analyse d'interférences de
       Fusion (`Design.analyzeInterference`, faces en contact exclues).
     - Il remet le paramètre à sa valeur d'origine, sans enregistrer.
   - Relancer `sim.py fusion-script sim.yaml` : il résume `fusion_sweep.json` dans
     `fusion_sweep_summary.json`.
     - `in_use_pose` : interférences dans la pose d'usage (constat de conception).
     - `collisions` : chaque paire qui se heurte, avec la première valeur où elle apparaît.
       C'est une butée ou un blocage sur la course.
     - `free_values` : les valeurs du paramètre sans collision, c'est-à-dire la course réelle.
   - Licence Fusion personnelle sans extension Simulation : pas de calcul de contraintes ni de
     chute dans Fusion. Ils restent dans MuJoCo et scikit-fem.
   - L'étude de mouvement (Motion Study) de Fusion n'est pas pilotable par l'API. Pour **voir**
     le pliage, l'opérateur l'ouvre lui-même dans Fusion, avec les liaisons du modèle.
4. **Variantes** : `detach` (pièce posée et non fixée) et `attach_only` (n'autoriser qu'un
   contact) testent une correction sans toucher la CAO. Les relancer en `out` séparés.
5. **Prise, charges, maintiens** : puis `sim.py mjcf sim.yaml`.
   - `grip` : corps et point de prise réels.
   - `payloads` : charges libres (forme, taille, masse, position de départ).
   - `attached_masses` : charge logée dans un corps (téléphone dans son module).
   - Positions des objets : `"geometry:<objet>"` (centre lu dans `geometry.json` de l'export de
     la CAO) plutôt qu'un nombre tapé, qui ne suit pas une révision.
   - `holds` : maintiens pour `plier`.
   - Un corps se désigne par `{solid: n}` (solide CAO), stable d'une variante à l'autre.
   - Une pièce sans contrepartie de fixation dans la CAO se met dans `ignore` et devient un constat.
6. **Scénarios** : `sim.py run sim.yaml`.

   | Scénario | Ce qu'il vérifie | Résultat lu |
   |---|---|---|
   | `porter` | tenue statique à la main | force à la prise, pic par pivot |
   | `balancer` | marche, oscillation de la main | pics dynamiques, charges qui glissent ou tombent (`lost`) |
   | `lacher` | chute depuis la hauteur prévue | pic d'impact par pivot (dépend de la raideur de contact : tendance, pas valeur) |
   | `plier` | pliage et dépliage à la main | `fold_distance_mm.change` ; proche de 0 = mécanisme bloqué ; `bbox_end_mm` = encombrement replié |

   Les amplitudes, fréquences, hauteurs et forces de main viennent d'une source, ou sont marquées
   `assumed`.
   - `without_payloads: true` pour `plier` : on plie à vide.
   - **Un pliage réaliste** (retour de l'utilisateur, porteur d'escalade) :
     - `self_collision: true` : les pièces se touchent (seules les paires reliées par un pivot
       s'ignorent) ; le pliage s'arrête quand les bras sont pliés, au lieu que les faces se
       traversent ;
     - le geste de la main en entier : la poussée sur la face, **et** le sens où l'on plie les
       genoux (une petite poussée sur chaque maillon vers où il doit aller, par exemple vers le
       centre) ; sans elle, chaque genou part au hasard ;
     - `pivot_stiffness: stiff` pour lire le mouvement ;
     - une variante **rangée avec** les modules et une **sans** (`ignore`), pour l'encombrement
       replié de chacune (`bbox_end_mm`) ;
     - regarde la vidéo jusqu'au bout : une face qui passe de l'autre côté d'une autre est un
       mouvement impossible, donc une erreur du modèle.
   - `fold_measure` suit la distance entre deux corps dans **tous** les scénarios
     (`max_change`), pour repérer un cadre qui se referme en marchant.
   - **Vidéos** : `sim.py render sim.yaml` fait comme `run` et enregistre chaque scénario dans
     `<out>/videos/<scénario>.mp4` (1280×720, 30 i/s ; réglages dans `video:`).
     - La caméra suit la pièce tenue.
     - Chaque corps imprimé a sa couleur, constante d'une variante à l'autre.
     - `<scénario>.json` donne les résultats et les **repères** (pics, lâcher, charge perdue,
       pliage maximal, avec leur instant). C'est là que se posent les constats dans la revue.
7. **Pièces critiques** : `sim.py fea sim.yaml`.
   - `fea[]` décrit chaque pièce : solide visé, zone encastrée, zone chargée, direction, et
     `force_from_pivot` pour reprendre le pic trouvé par `run`.
   - Pièce posée et soudée au cadre (latte, panier) : `force_from_weld` (nom de la soudure, ou
     liste : somme au même scénario, ou `combine: max` pour des pièces identiques), `share` pour
     la part portée par la pièce calculée (une traverse porte la moitié de chaque latte).
     `from_scenarios` écarte les scénarios hors usage (meuble renversé).
   - Deux appuis : `fixed_box_mm` accepte une liste de boîtes (latte sur deux traverses).
   - **Choc** (objet lâché) : `drop: {mass_kg, height_mm}` sans `force_n`. La force vient de
     l'énergie, F = m·g·(1 + √(1 + 2·k·h / (m·g))), avec la raideur k de la pièce calculée au même
     endroit. Ne pas reprendre le pic de contact du solveur pour un choc : il dépend de sa raideur
     de contact.
   - Résistance : la valeur **Z** de la fiche du filament (`str.fea.isotropic`), multipliée par
     `anisotropy_factor` si la charge sépare les couches (`str.anisotropy.hook`, 0,55 pour le PLA).
   - `load_factor` vient de la politique de sécurité de l'atelier (`safety_policy`).
   - Lire `margin` : en dessous de 1, échec.
8. **Rapport** : `sim/sim.md`.
   - Chaque pièce, corps ou liaison cité porte son code de `codes.yaml` (`kb/nomenclature.md`),
     par exemple « col de PSV3-P01.12 ». Un pivot se nomme par les deux corps qu'il relie.
   - Un tableau par scénario, puis les marges FEA, la liste de ce qui tombe ou se bloque, et les
     corrections proposées.
   - Puis les **éprouvettes que la simulation désigne** : la liaison la plus chargée, avec la
     force à appliquer, transmise à `test`.
   - **Mode Batchivo** : les constats de la simulation s'ajoutent à la **revue de `check`**
     (`add_preflight_review_items`), pour que l'opérateur les valide, les rejette ou y réponde
     comme les autres.
     - Titre préfixé « Simulation : », puis l'action attendue ; corps selon
       [`kb/review-writing.md`](../kb/review-writing.md) (ce qu'on a trouvé, pourquoi, ce que tu
       dois faire, options, mots expliqués).
     - Ancres sur les pièces de la revue, en coordonnées de la CAO publiée. Attention à la pose :
       la CAO à mi-course n'est pas la pose simulée.
     - Ancre vidéo `{video_key, time_s}` sur le repère du scénario, une fois les vidéos envoyées
       (`upload_preflight_review_video`).
     - Les essais désignés deviennent des suggestions qui répondent à leurs constats.
     - Un constat de `check` que la simulation infirme reçoit une **réponse** (jamais une
       décision : c'est à l'opérateur de trancher).
     - Les pics de force deviennent une entrée `measurement` de l'idée.

## Relancer sur le modèle revu

`simulate` porte sur la conception que l'opérateur a validée dans la revue `check`, pas sur une
version antérieure.

1. Lire la revue (`get_preflight_review`, `get_preflight_review_feedback`) :
   - les constats acceptés : la CAO doit avoir changé en conséquence ;
   - les constats rejetés : on simule tel quel ;
   - les réponses de l'opérateur : charges réelles, rôle des pièces, hypothèses.
2. Réexporter le STEP depuis Fusion (MCP), dans la pose d'usage, **à partir de la version revue**.
   Noter la version du document dans `sim.yaml` → `source_version`, et vérifier qu'elle
   correspond au `source_label` de la revue. Si la CAO a changé depuis la revue, le dire à
   l'opérateur avant de simuler.
3. Reprendre dans `sim.yaml` les réponses de l'opérateur. Une hypothèse confirmée passe de
   `assumed` à `observed` ou `measured`, avec sa source.
4. Cocher `check.validated` (avec `validated_on` et `by`), puis :
   - `build`, `mjcf` ;
   - le balayage Fusion ;
   - `render` (il refait `run` et filme) ;
   - `fea`.
5. Publier dans la **même revue** :
   - les nouveaux constats ;
   - les vidéos et leurs repères ;
   - les réponses aux constats que la simulation confirme ou infirme.

   Les constats d'une simulation précédente que les nouveaux résultats rendent caducs reçoivent
   une réponse. On ne les supprime pas : c'est à l'opérateur de les rejeter.

## Contrôles avant de croire un chiffre

- `porter` : la force à la prise égale le poids total (`check.weight_n` dans `results.json`).
  Sinon, une masse manque. Par exemple, une charge sans inertie explicite pèse 0 avec
  `inertiafromgeom="false"`.
- **Regarder la vidéo (ou 4 à 5 images) avant de lire un chiffre.** Une pièce qui bascule hors
  de son plan, une charge qui saute au départ : le mouvement le montre tout de suite, les
  chiffres non (pliage du porteur : une rotule au genou donnait des pics de 260 N).
- `initial_penetration_mm` vide : une charge coincée dans les enveloppes convexes précharge tout
  le cadre (le porte-sac v3 montait à 45 N de pivot sans gravité). Mesurer d'abord la distance
  sur le **maillage exact** : si la charge n'y touche pas, ce sont les enveloppes (poche) ;
  affiner ce corps avec `coacd_bodies`. Sinon réduire ou déplacer la charge.
- Pivots : `build` prévient quand deux ancrages sont à moins de 2 mm (une rotule). Maillons
  empilés avec jeu axial : l'axe traverse les deux, l'ancrage prend toute leur épaisseur.
- Après une révision de la CAO : réexporter (`geometry.json`), refaire `build` ; un volume sans
  étiquette arrête `build`, mettre `labels` à jour.
- Pics identiques en `porter` et en `balancer` : signe de précharge, pas de charge.
- `fold_measure` : un mécanisme libéré qui se referme en marchant (`max_change` de quelques mm)
  a besoin d'un verrou.
- `plier` : poussée constante sans butée ni frein, donc ses pics sont des artefacts
  d'accélération. Il répond à « ça plie ou pas », pas à « quelle force ».
- Maintiens (`holds`) et prise sont des soudures raides (`solref` 0,002). Avec la valeur par
  défaut de MuJoCo (0,02), le corps « tenu » bouge de plusieurs centimètres.

## Limites à écrire dans le rapport

- Corps rigides : ni flexion des bras, ni rupture dans la simulation dynamique.
- Le mécanisme ne se cogne pas lui-même : les contacts entre corps du cadre sont exclus, car les
  enveloppes convexes sont trop grossières pour un jeu de 0,3 mm. Les butées viennent de la CAO.
- FEA linéaire, isotrope, sur solide plein : elle **surestime** la pièce (`str.fea.isotropic`).
- Ni fatigue (`str.fatigue.pla`) ni fluage (`str.creep.datasheets`) : il faut un essai long.

## Sortie

Corps et pivots détectés, tableau des scénarios, marges FEA, constats, éprouvettes désignées.
Prochaine commande : `test`, avec la force de la liaison critique.
