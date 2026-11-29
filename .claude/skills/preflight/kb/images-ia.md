# Images IA : précision, fidélité, coût

Leçons tirées du porteur d'escalade v4 (2026-11-29, 27 images, 0,17 $). À lire avant tout
`concept`, toute question de style dans `design` et tout `render` avec retouche IA.

## 1. Le texte seul ne place rien

Un modèle texte vers image (flux-schnell, 0,003 $) invente le mécanisme et pose les objets où il
veut, quelle que soit la précision du prompt. Sur 16 images texte seul :

- aucune ne montre les bras pliants à genou ;
- les modules deviennent des poches en tissu ;
- le téléphone, les écouteurs et la gourde sont mal placés ou absents.

Usage légitime : **ambiance et pistes de style** (forme générale, couleurs, finition), à bas coût.
Jamais pour valider une disposition, un mécanisme ou une image de vente.

## 2. Un prompt précis, quand même

Même pour de l'ambiance, un prompt flou donne une image inutile. Un bon prompt, en anglais (le
modèle le suit mieux) et sous 2000 caractères, dit dans cet ordre :

1. **Contexte d'usage** : le lieu (pied de falaise, atelier, voiture) et 1 ou 2 objets du
   milieu (sac de corde, chaussons). Une image de studio ne dit rien de l'usage.
2. **Objet et cotes hors-tout** en cm, depuis `params.yaml`.
3. **Structure, partie par partie** : ce qui est rigide, ce qui bouge et comment (« two flat links
   pinned to the corners and hinged in the middle like a knee, so the arm folds inward »). Nommer
   le mécanisme par une analogie connue aide (« like a folding drying rack »).
4. **Modularité** : ce qui s'accroche, où et comment (« separate pockets hang by hooks on the
   outside of the FRONT frame »).
5. **Emplacement de chaque objet porté**, avec des repères absolus en majuscules : FRONT / BACK,
   left / right, top / bottom ; et sa taille relative (« taller than the caddy »).
6. **Matière et style** (couleurs des bobines réelles, mat, couches visibles), puis ce qui est
   interdit (pas de métal, pas de tissu si la pièce est imprimée).
7. **Point de vue** choisi pour montrer ce qui compte (« three-quarter view from the front-right
   showing the front pockets, the folding arms and the bottle at the back »).

Garder deux variantes par prompt : **sans style** (ce que le modèle invente) et **avec style**
(ce qui est décidé). Écrire les prompts dans `work/<slug>/prompts_images_<version>.md`.

## 3. Partir d'un croquis ou d'un rendu : moins cher et fidèle

Pour un visuel qui doit respecter la géométrie, **ne pas** itérer sur le texte. Partir de l'image
qu'on a déjà :

- le PNG du croquis (`sketch`) ;
- ou un rendu couleur de la vraie géométrie (pyvista hors écran ou Blender), avec les objets
  portés modélisés en volumes simples à leur place (`OBJ_SOLIDS` du croquis exportés en STEP).

Puis `image_edit` (flux-kontext-pro, 0,04 $, une image d'entrée) avec une consigne qui :

- garde « the exact geometry, proportions and layout unchanged » ;
- nomme chaque volume de substitution par sa couleur et sa place et dit ce qu'il devient (« the
  blue cylinder in the round cup at the back is a 1-litre water bottle ») ;
- précise matière et décor.

Une photo guidée coûte autant que 13 images texte et sert du premier coup. Si un rendu sans objets
est retouché, le modèle place lui-même les objets, et mal : toujours mettre les volumes de
substitution dans le rendu.

## 4. Objets réalistes : bibliothèque, composition, harmonisation

Un volume de substitution retouché reste souvent un bloc (cylindre, pavé). Pour des objets crédibles :

0. **Chercher d'abord dans la bibliothèque** `preflight/work/assets_objets/assets.yaml` : un
   objet déjà généré se réutilise par son `asset_id`, sans rien payer.
1. **Générer chaque objet manquant seul** (`concept_image`, texte seul, 0,003 $ l'image, 2
   essais) : même point de vue que le rendu, fond blanc uni, aucun autre objet. `target_type`
   `none` : l'asset n'appartient à aucune idée.
2. **Le détourer** avec `background_remove` (≈ 0,0003 $) : un objet blanc sur fond blanc (sac,
   boîtier d'écouteurs) ne se détoure pas par la couleur.
3. **L'inscrire dans la bibliothèque** : fichier, `asset_id` de la photo et du détourage, ce
   qu'il montre, l'angle de vue.
4. **Composer localement** (`scripts/compose_objects.py`), à partir de trois rendus de la même
   caméra :
   - le rendu **sans** les volumes de substitution (fond de composition) ;
   - pour chaque objet, sa silhouette entière (place et taille) et sa partie visible (les
     barres devant lui restent devant) ;
   - voir `render_styles.py --masks <style> <vue> <LxH> [zoom]` du porteur d'escalade.
5. **Harmoniser** avec un seul `image_edit` (lumière, ombres, décor), en gardant objets et
   géométrie en place.

`image_edit` n'accepte qu'une image d'entrée : la composition se fait donc avant, en local, pas
dans le modèle.

## 5. Coût et budget

| Usage | Capacité | Prix | Quand |
|---|---|---|---|
| Ambiance, pistes de style | `concept_image` | 0,003 $ / image | à 2 ou 4 images par prompt |
| Objet de bibliothèque | `concept_image` + `background_remove` | 0,003 $ + 0,0003 $ | une fois par objet, réutilisé |
| Photo fidèle depuis rendu | `image_edit` | 0,04 $ | une par vue retenue |

Annoncer l'estimation (`estimate_generation`) et attendre l'accord avant chaque lot ; au plus 3
travaux en parallèle. Noter coût et bilan (ce qui est fidèle, ce qui ne l'est pas) sur l'idée.
Adopter **toutes** les images sur l'idée (`adopt_generation_output`) avec un `alt_text` qui dit
la version, le prompt et le verdict : le fil de l'idée garde la trace de ce qui a été essayé.
