# /preflight concept — aperçu produit stylé, à partir d'un modèle validé

But : voir **à quoi ressemblera le produit une fois sur le marché**, une fois qu'on sait qu'il
marche :
style, finition, couleur, mise en situation. C'est un outil de décision (« est-ce que ça se
vendrait ? »), **pas une image de vente** : elle ne montre pas le produit réel (voir `render`).

Étape facultative, payante (Replicate via Batchivo) : ne la lance **qu'à la demande explicite**
de l'utilisateur.

## Prérequis

- Modèle validé (règle 9 de `SKILL.md`) : revue `check` acceptée, `simulate` passé (agencement
  et scénarios), `slice` fait. Sinon, dis ce qui manque et propose cette étape. Une image faite
  plus tôt montre un produit qui peut encore changer, ou ne pas se monter.
- Mode Batchivo avec le scope `genai` sur le jeton, et une clé Replicate dans
  Batchivo (Réglages). Sans l'un ou l'autre, dis-le et propose la planche de rendus couleur
  gratuite (`design`, étape 7).

Lis d'abord [`kb/images-ia.md`](../kb/images-ia.md) : ce que le texte seul sait faire (ambiance,
pistes de style) et ne sait pas faire (placer des objets, montrer un mécanisme), comment écrire un
prompt précis, et pourquoi partir du croquis ou d'un rendu coûte moins cher et donne plus juste.

## Boucle question → visuel → validation

Chaque décision de style se prend **sur un visuel**, jamais sur une description :

1. pose une question courte, avec 2 à 4 options ;
2. montre un visuel par option, du moins cher au plus cher :
   - planche de rendus couleur de la vraie géométrie (gratuit, voir `design`) ;
   - image texte seul pour une ambiance (0,003 $) ;
   - photo guidée depuis le croquis ou un rendu (0,04 $) ;
3. l'utilisateur choisit, combine (« formes de A, couleurs de B ») ou rejette ;
4. note la décision (`add_idea_entry`, kind `decision`) et ce qui reste en option pour une autre
   version, puis passe à la question suivante.

Une remarque de l'utilisateur sur un visuel (« le téléphone n'est pas au bon endroit », « on ne voit
pas la gourde ») corrige le prompt **ou** la source de l'image ; quand elle porte sur la
disposition, passe à la photo guidée plutôt que de réécrire le texte.

## Étapes

1. **Préciser le style avec l'utilisateur** (au plus 3 questions, propositions par défaut tirées du
   contexte) :
   - **marché et canal** : Etsy, boutique, salon… et le public visé (`intent.yaml`) ;
   - **style** : ex. minimaliste scandinave, technique/industriel, organique, ludique ; matière
     visuelle (mat, texturé, bois-PLA, soie) ;
   - **couleurs** : celles des bobines réellement disponibles (`list_spools`) en priorité, pour que
     l'aperçu soit fabricable.
   Si l'utilisateur ne sait pas, propose 2 ou 3 styles qui marchent sur le canal visé et laisse-le
   choisir.
2. **Estimer le coût** : `list_generation_capabilities` puis
   `estimate_generation(capability="concept_image", …)`. Annonce le coût et le nombre d'images ;
   attends l'accord.
3. **Générer**. Pour une ambiance, deux prompts texte, **sans style** (ce que le modèle invente)
   et **avec style** (ce qui est décidé), écrits dans `work/<slug>/prompts_images_<version>.md`
   selon `kb/images-ia.md` §2. Pour un visuel qui doit respecter la géométrie, `image_edit` depuis
   le croquis ou un rendu (§3) ; pour des objets portés réalistes, la bibliothèque d'objets et la
   composition (§4). Détail de l'appel :
   - `upload_generation_input` avec le PNG du croquis (ou réutilise l'image d'idée créée par
     `sketch`) ;
   - `start_generation(capability="concept_image", inputs={prompt, style, count,
     input_assets=[{"type": "asset", "id": <id du croquis>}]}, target_type="idea",
     target_id=<idée>)` (ou le modèle). Le prompt décrit la pièce **dans les proportions du croquis**
     (cotes hors-tout de `params.yaml`), le matériau d'impression FDM retenu, l'usage en situation
     et le style choisi ; il interdit ce que la pièce n'aura pas (pas de métal, pas de pièce
     moulée lisse si les couches resteront visibles).
   - Suis le travail avec `get_generation_job` ; récupère les images avec `get_generation_output`.
4. **Comparer au croquis** : signale tout écart de forme ou de proportion que l'image introduit
   (une image générée ne peut pas modifier une cote). Ce que l'utilisateur aime dans l'image et
   qui change la géométrie repart dans `params.yaml` **puis** dans `sketch` (nouvelle validation).
5. **Adopter** toutes les images, retenues ou non, avec un `alt_text` qui dit la version et le
   verdict : le fil de l'idée garde la trace de ce qui a été essayé. L'image retenue sur l'idée ou le modèle (`adopt_generation_output`) ; son origine
   reste `ai` et elle est marquée concept, jamais image de vente. Batchivo exige
   `confirm_not_real_item=true` pour une image concept : ne le passe qu'après avoir dit à
   l'utilisateur que l'image ne montre pas le produit réel.

## Enregistrement

Mode Batchivo : `update_design_brief(steps={"concept": "done"})`, avec dans le dossier le style
retenu (une ligne dans `plan_md` : « style produit : … ») pour que `render` le reprenne.
Mode local : images dans `work/<slug>/images/concept/` et la même ligne dans `plan.md`.

## Sortie

Images générées avec leur coût (et le cumul du mois), fidèles ou non et pourquoi, style retenu, écarts au croquis, prochaine commande (`design`, ou
`sketch` si la géométrie a changé).
