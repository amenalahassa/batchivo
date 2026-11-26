# /preflight render — images de vente

But : des images qui montrent **le vrai produit**, belles et honnêtes.

## Sources, de la plus fidèle à la moins fidèle

1. **Photo de la pièce imprimée** (origine `photo`).
2. **Rendu de la vraie géométrie** avec Blender MCP : studio, vues techniques, vue éclatée, cotes
   (origine `render`). Le script de scène peut s'inspirer de `modeling/design/*/build_*.py`.
3. **Retouche IA** d'une photo ou d'un rendu via Batchivo (Replicate) : amélioration, détourage,
   agrandissement, mise en scène (origine `ai`, dérivée de 1 ou 2).

Une **image concept** ou une **ébauche image vers 3D** n'est jamais une image de vente : elle ne
montre pas le produit réel.

## Étapes

1. Liste les vues utiles au canal (Etsy : vue principale, usage en situation, dimensions,
   détails, montage).
2. Rendus Blender : importe le STEP/STL final, matériau et couleur du filament retenu, éclairage
   studio, fond neutre ; une vue cotée avec les dimensions hors-tout.
3. Retouches IA : **uniquement à la demande de l'utilisateur** (payant), en indiquant le coût
   estimé si Batchivo le donne.
4. Chaque image garde son origine (`photo`, `render`, `ai`) ; mode Batchivo : adopte-la comme
   image produit avec cette origine.

## Sortie

Liste des images avec leur origine, prochaine commande (`ship`).
