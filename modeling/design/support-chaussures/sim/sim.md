# Simulation — support à chaussures v2.2

Commande : `/preflight simulate` (MuJoCo pour les mouvements, éléments finis pour la résistance).
Configurations : `make_sim.py` → `sim_bottes.yaml`, `sim_chute.yaml`. Résultats : `out/`, `out_chute/`.
Modèle : commit 7cec219 (fente 1 mm). Revue check validée le 2026-11-30.

## Ce qui a été simulé

Le meuble est posé au sol, dos au mur, **sans fixation**. Les lattes, barques et paniers sont des
pièces à part. Chaque barque coulisse dans son cadre jusqu'à sa butée (20 cm).

| Scénario | Ce qu'on fait | D'où vient la valeur |
|---|---|---|
| Bottes posées | 4 paires de bottes (1,88 kg chacune) sur les lattes | masse supposée (fiche d'intention, 7,5 kg par plateau) |
| Tirer la barque (bas, haut) | tirer la barque pleine d'eau jusqu'à la butée, 44,5 N au plus, 0,3 m/s | [ASTM F2057-23](https://cdn.standards.iteh.ai/samples/114409/0e24d8530f31439eabaf02dae5458cad/ASTM-F2057-23.pdf) (10 lbf) ; vitesse des bancs d'essai de tiroirs EN 15338 ([Hegewald & Peschke](https://www.hegewald-peschke.com/test-applications/testing-of-furniture/testing-of-drawers/)) |
| Basculer en tirant le haut | meuble vide, 44,5 N horizontaux en haut | ASTM F2057-23, reprise par la [CPSC](https://www.cpsc.gov/Business--Manufacturing/Business-Education/Business-Guidance/Clothing-Storage-Units) |
| Basculer 60 lb sur la barque haute | barque haute ouverte, 267 N vers le bas sur son bord | ASTM F2057-23 (60 lb sur l'élément ouvert) |
| Botte qui tombe | une paire lâchée de 5 cm sur les lattes du haut | hauteur supposée |

Matière : PETG, rigidité 2116,8 MPa et résistance 42,8 MPa (à travers les couches, valeur prudente) :
[fiche PolyLite PETG V5.4](https://polymaker.com/wp-content/uploads/lana-downloads/PolyLite_PETG_TDS_EN_V5.4.pdf).
Coefficients de sécurité de l'atelier (politique, non sourcée) : 4 pour une charge permanente,
3 pour un choc.

## Résultats

| Scénario | Résultat |
|---|---|
| Bottes posées | aucune botte ne bouge (≤ 6 mm de tassement) ; latte la plus chargée 13,2 N (SCH-P59, SCH-P74) |
| Tirer la barque du bas gauche (SCH-P24) | la barque va jusqu'à 20 cm et s'arrête ; choc en butée 239 N ; meuble penché de 0,01° ; bottes en place |
| Tirer la barque du haut gauche (SCH-P69) | même chose ; choc en butée du même ordre |
| Basculer en tirant le haut | **le meuble se renverse** (au-delà de 30° à 1,23 s) |
| Basculer 60 lb | **le meuble se renverse** (66°, à 1,77 s) |
| Botte qui tombe | les bottes retombent et restent dans leur baie (décalées de 1 cm, touchent le mur) |

Calcul à la main du basculement : 3,5 kg × 9,81 × 0,15 m (bras du poids) / 0,45 m (hauteur) ≈ 12 N.
Le meuble vide se renverse donc dès 12 N tirés en haut, bien moins que les 44,5 N de la norme.

### Résistance (éléments finis)

| Pièce | Force | Contrainte | Marge (≥ 1 : tient) |
|---|---|---|---|
| Latte, usage courant | 18,8 N (latte la plus chargée quand on tire la barque) × 4 | 10,9 MPa | **3,9** |
| Traverse du milieu, niveau 1 | 45,7 N (moitié des 8 lattes) × 4 | 0,6 MPa | 71 |
| Traverse du milieu, niveau 2 | 55,2 N × 4 | 0,7 MPa | 59 |
| Latte, botte qui tombe | 194 N (1,88 kg de 5 cm sur une latte de raideur 16,6 N/mm) × 3 | 84 MPa | **0,51** |

La force du choc vient de l'énergie de la chute (masse × hauteur), pas du pic de contact du
logiciel, qui dépend de sa raideur de contact. C'est une borne haute : toute la botte tombe sur une
seule latte, sans amortissement par la semelle.

Sans coefficient de sécurité, la latte sous le choc travaille à 28 MPa pour 42,8 MPa permis
(rapport 1,5). Le calcul suppose une latte pleine ; la latte imprimée (peau seule, rigidité 75 %)
est un peu moins raide, ce qui réduit la force du choc, mais sa section porte moins : environ
32 MPa (rapport 1,3).

## Limites

- Le calcul de résistance suppose une pièce pleine et une matière identique dans toutes les
  directions : il surestime la pièce imprimée. Un essai de casse reste obligatoire.
- Le choc en butée de la barque (239 N) dépend de la raideur de contact du logiciel : c'est une
  tendance, pas une valeur à reprendre telle quelle.
- Masses des bottes, frottements (0,3 et 0,5) et hauteur de chute sont supposés.
- Après le renversement, la simulation s'arrête 0,3 s plus tard : la suite (meuble couché) n'est
  plus fiable avec des enveloppes approchées.

## Ce qu'il faut faire

1. **Fixation au mur : reste en option** (décision du 2026-11-30). Sans fixation, le meuble ne
   passe pas l'essai anti-basculement : la notice et la fiche produit l'écrivent clairement
   (équerre fournie, risque de renversement sans fixation).
2. **Éprouvette latte** : lâcher 1,9 kg de 5 cm au milieu d'une latte posée sur deux appuis de
   8 mm. Si elle casse : latte pleine (remplissage), latte plus épaisse, ou accepter que les bottes
   se posent et ne se lâchent pas.
3. **Éprouvette butée** : tirer d'un coup une barque pleine jusqu'à la butée, 10 fois, et regarder
   l'ergot et le talon.
4. Traverse du milieu : très au-dessus du besoin (marge 59 à 71). On peut l'alléger plus tard, après
   l'essai de la latte.
