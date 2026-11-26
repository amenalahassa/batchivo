# /preflight concept — aperçu produit stylé, à partir du croquis validé

But : voir **à quoi ressemblera le produit une fois sur le marché**, avant de le modéliser en 3D :
style, finition, couleur, mise en situation. C'est un outil de décision (« est-ce que ça se
vendrait ? »), **pas une image de vente** : elle ne montre pas le produit réel (voir `render`).

Étape facultative, payante (Replicate via Batchivo) : ne la lance **qu'à la demande explicite**
de l'utilisateur.

## Prérequis

- Croquis validé (`sketch` à `done`). Sinon : `sketch`.
- Mode Batchivo avec le scope `genai` sur le jeton, et une clé Replicate dans
  Batchivo (Réglages). Sans l'un ou l'autre, dis-le et propose `design` directement.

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
3. **Générer** à partir du croquis :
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
5. **Adopter** l'image retenue sur l'idée ou le modèle (`adopt_generation_output`) ; son origine
   reste `ai` et elle est marquée concept, jamais image de vente. Batchivo exige
   `confirm_not_real_item=true` pour une image concept : ne le passe qu'après avoir dit à
   l'utilisateur que l'image ne montre pas le produit réel.

## Enregistrement

Mode Batchivo : `update_design_brief(steps={"concept": "done"})`, avec dans le dossier le style
retenu (une ligne dans `plan_md` : « style produit : … ») pour que `render` le reprenne.
Mode local : images dans `work/<slug>/images/concept/` et la même ligne dans `plan.md`.

## Sortie

Images générées avec leur coût, style retenu, écarts au croquis, prochaine commande (`design`, ou
`sketch` si la géométrie a changé).
