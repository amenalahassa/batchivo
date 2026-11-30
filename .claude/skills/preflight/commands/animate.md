# /preflight animate — animation d'usage du croquis validé (facultatif)

But : montrer le produit **en train de servir**, à partir de la géométrie du croquis, pour que l'utilisateur
voie en quelques secondes ce qu'un plan coté cache : un objet qui bascule quand on soulève la poignée,
une anse qui heurte la gourde en se repliant, un module qui ne passe pas sur son rail. C'est aussi un
**contrôle** : l'audit d'anatomy vérifie les jeux à chaque image du mouvement, donc sur toute la course
du pliage, ce que `check_sketch.py` ne voit pas.

Outil : le skill **anatomy** (`~/.claude/skills/anatomy`, MIT, figures isométriques SVG/WebGL, mode 3D
par groupes `hinge` / `slide` / `turn` / `free`). Mouvement **cinématique**, imposé : ce n'est pas de la
physique. Pour des forces ou une chute réelle, c'est `simulate` (MuJoCo) ; si `sim/results.json` existe,
les trajectoires des objets libres en viennent.

## Prérequis

- Croquis **validé** par l'utilisateur et `check_sketch.py` à `n_fail == 0`.
- Le script du croquis définit `JOINTS` pour chaque articulation ou glissière de l'intention (pliage,
  modules). Sans `JOINTS`, seules les scènes « poser » et « porter » sont possibles : le dire.
- Node ≥ 20.10 et Chrome ou Chromium (captures et audit d'anatomy).
- Skill anatomy installé. Sinon, proposer `npx skills add wheresryan22/anatomy -g -a claude-code`
  (~25 Mo de code tiers) et attendre l'accord.

## Étapes

1. **Scène 3D** depuis le croquis :
   ```
   python scripts/sketch_to_scene.py <slug>_sketch.py work/<slug>/sketch/sketch_reqs.yaml work/<slug>/animate/scene.json
   ```
   Chaque pièce est l'intersection de ses trois vues, découpée en boîtes convexes (le mode 3D d'anatomy
   n'accepte que des pièces convexes) ; un disque ou un anneau vu de dessus reste rond, avec son fond.
   Lis les avertissements : une pièce absente d'une vue n'est pas reconstruite.
2. **Estimer, puis faire confirmer — ne rien lancer avant le oui.** À partir de `scene.json` :
   - pièces = boîtes + ronds + détails réels du plan (axes, vis, queues d'aronde) ; objets ; articulations ;
   - taille anatomy : **Figure** (40–80 pièces, SVG 2D : seulement *poser* et *étendre*, des
     translations ; moins d'une heure), **Hero** (dès qu'une scène fait tourner une pièce, *porter* ou
     *plier*, car il faut le mode 3D ; ou 80–150 pièces : 2 à 4 h), **Epic** (au-delà : ne pas lancer,
     proposer un Hero réduit) ;
   - scènes retenues parmi : *poser* les objets, *porter* (soulever par `HANDLE`, balancer), *plier*
     (chaque `JOINTS` hinge sur sa plage), *étendre* (chaque `JOINTS` slide) ;
   - ce que ça coûte : durée d'agent estimée, Chrome sans interface lancé en local, rien d'envoyé en ligne.
   Présente-le et demande :
   > Animation d'usage : <taille>, <n> pièces, scènes <liste>, environ <durée> d'agent. On lance ? (oui / réduire / non)
3. **Lancer dans un sous-agent en arrière-plan** (outil Agent, `general-purpose`, `run_in_background: true`,
   modèle par défaut de la session) pour que la session principale reste libre. Le brief du sous-agent :
   - lire `~/.claude/skills/anatomy/SKILL.md`, `references/3d.md`, `references/motion.md` et l'exemple
     `examples/turning-dial/` ;
   - écrire `modeling/design/<slug>/animate/build.mjs` qui lit `scene.json` : **toute** cote vient de la
     scène (règle « truth first » d'anatomy) ; les détails ajoutés ne sont que des éléments réels du plan
     (axes, vis, queues d'aronde, rainures), jamais des pièces inventées ;
   - objets transportés en matière neutre (`tone: "lo"`), pièces imprimées en `mid`, la pièce que la scène
     montre (anse, module) en `lit` ;
   - groupes : un `hinge` par `JOINTS` hinge (`point`, `axis`, `range`), un `slide` par glissière, un `free`
     par objet ; dans *porter*, un objet dont la rétention (`K3` de `check_sketch.py`) est sous `min_ratio`
     **bascule** dans l'animation au lieu d'être maintenu artificiellement ;
   - `node build.mjs --audit` jusqu'à `audit passed` **sans déplacer de pièce** : une collision pendant
     *plier* est un **résultat de conception** à rapporter (pièce, angle), pas un défaut de dessin à cacher ;
   - captures avec `scripts/capture.mjs` et une planche par scène avec `scripts/drive.mjs` ;
   - ne jamais publier dans la galerie anatomy ni envoyer quoi que ce soit en ligne.
4. **Rapporter** quand le sous-agent revient : chemin de la page HTML, planche PNG de chaque scène,
   collisions trouvées pendant les mouvements (avec l'articulation et l'angle), objets qui basculent.
   Une collision ou un basculement renvoie à `sketch` : corrige `params.yaml`, refais `check_sketch.py`,
   et ne relance l'animation qu'avec l'accord de l'utilisateur (nouvelle estimation).

## Enregistrement

- Mode local : `work/<slug>/animate/` (scene.json, planches PNG, lien vers la page HTML).
- Mode Batchivo : planches PNG rattachées à l'idée (`upload_idea_image`, puis `add_idea_entry` « animation
  d'usage : <résultat> »).

## Sortie

Page HTML, planches, résultats de l'audit de mouvement, retour éventuel vers `sketch`, puis la suite
(`design` ; les images `concept` attendent `check`, `simulate` et `slice`).
