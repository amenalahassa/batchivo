# /preflight ship — dossier de vente

But : réunir ce qu'il faut pour vendre la pièce sans mauvaise surprise : sécurité, avertissements,
licences, coût réel. **Rien n'est publié par cette commande.** Information, pas avis juridique.

## Prérequis

`risk.md` sans arrêt net ; pour une pièce porteuse, un essai `pass` enregistré par `learn`.
Sinon, dis ce qui manque et arrête-toi.

## Contenu de `release/`

1. **Fiche technique** : fonction, matériau, dimensions, charge admissible **testée** (pas
   calculée), température max d'usage, entretien.
2. **Informations de sécurité** (GPSR, `reg.eu.gpsr`) : fabricant ou personne responsable dans
   l'UE, identification du produit, avertissements. Pour une pièce en voiture : température et
   charge. Rédige en langage simple.
3. **Licences** : CAO utilisée et sa licence (`reg.cad.*`), modèles tiers éventuels
   (`reg.license.*`), conformité à la règle de conception originale d'Etsy (`reg.etsy.original-design`).
4. **Responsabilité** : rappel de `reg.eu.pld-2024-2853` (produits mis sur le marché à partir du
   9 décembre 2026, fichiers numériques inclus) ; conserver le dossier technique.
5. **Coût réel** : mode Batchivo → moteur de prix de Batchivo (matière, machine, main-d'œuvre,
   emballage, frais de canal, taux d'échec mesuré) ; ne recalcule pas à côté. Mode local : liste
   les postes (matière, électricité, temps machine, main-d'œuvre, post-traitement, échecs,
   amortissement des heures de conception et des prototypes, frais de marketplace) avec
   `[À PRÉCISER]` là où il manque une valeur.
6. **Images** : celles de `render`, avec leur origine.

## Sortie

Liste de contrôle « prêt à vendre » (fait / manque), chemin de `release/`.
