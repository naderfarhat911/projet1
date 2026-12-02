# Checklist de mise en ligne Shopify

Rien ne doit être publié, acheté ou envoyé sans validation du propriétaire.

## 1. Données et choix des produits
- [ ] Exports de classements placés dans `data/raw/` (gabarit : `data/templates/candidates_template.csv`) et sources notées dans `data/sources_log.md`
- [ ] Prix de marché canadiens renseignés (`market_median_price`) à partir de concurrents réels
- [ ] Coûts réels remplacent les ASSUMPTION de `config/costs.yaml` et `config/business.yaml`
- [ ] `python -m src.cli build` exécuté ; `reports/launch_batch.md` relu
- [ ] Échantillon commandé pour chaque produit retenu

## 2. Boutique
- [ ] Compte Shopify créé, domaine choisi
- [ ] Taxes canadiennes configurées ; devise CAD
- [ ] Zones et tarifs d'expédition cohérents avec le modèle de coûts
- [ ] Passerelles de paiement actives (Shopify Payments / PayPal)
- [ ] Pages légales FR/EN (voir `docs/legal_checklist.md`)
- [ ] Application de dropshipping connectée (DSers / CJ / Zendrop) ; fournisseur de secours identifié

## 3. Produits
- [ ] Importer `reports/shopify_import.csv` (produits en **brouillon**) ; remplacer les textes « À RÉVISER » par des descriptions vérifiées sur l'échantillon
- [ ] Photos réelles / libres de droits ; aucun visuel de marque protégée
- [ ] Vérifier chaque prix listé contre `shortlist.csv`

## 4. Test de bout en bout
- [ ] Commande test payée → transmise au fournisseur → suivi reçu → courriel bilingue au client
- [ ] Remboursement test

## 5. Lancement et mesure
- [ ] Pixel analytique / suivi des conversions
- [ ] Budget publicitaire limité par produit ; règle d'arrêt (SPEC §10)
- [ ] Mensuel : `python -m src.cli actuals --orders data/orders.csv --ads data/ad_spend.csv --month AAAA-MM`
