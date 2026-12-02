# Projet 1 — Vente en ligne au Canada de produits sourcés

Outil de sélection et de tarification de produits (AliExpress / Alibaba) à vendre
au Canada avec un **gain net cible de 33 %**. Spécification complète : [`SPEC.md`](SPEC.md).

## Démarrage

```bash
pip install -r requirements.txt
pytest                      # vérifie le moteur de prix et le pipeline
```

### 1. Calculer le prix d'un produit

```bash
python -m src.cli price --cost 8 --shipping 4
```

Affiche le prix minimal nominal, le prix listé (arrondi `.99`, protégé par le
scénario pessimiste) et le gain obtenu.

### 2. Construire le lot de lancement

1. Copier `data/templates/candidates_template.csv` dans `data/raw/` (par ex. `amazon_ca_maison.csv`) et le remplir avec des **classements réels** (rangs 11 à 20 utilisés ; les autres rangs sont ignorés). Noter la source dans `data/sources_log.md`.
2. Lancer :

```bash
python -m src.cli build
```

Sorties :

| Fichier | Contenu |
|---|---|
| `data/candidates.csv` | produits des rangs 11–20, convertis en CAD, dédoublonnés |
| `data/shortlist.csv` | ≤ 10 produits retenus, avec prix, gains et score |
| `reports/rejected.csv` | produits rejetés et raison |
| `reports/launch_batch.md` | rapport de décision |
| `reports/shopify_import.csv` | import Shopify, produits en **brouillon** |

### 3. Mesurer le gain réel

```bash
python -m src.cli actuals --orders data/orders.csv --ads data/ad_spend.csv --month 2026-12
```

Gabarits : `data/templates/orders_template.csv`, `ad_spend_template.csv`.
Signale les produits sous 33 % et applique la règle d'arrêt (≥ 30 commandes sous la cible).

### 4. Mode autonome (agents)

```bash
python -m src.agents.orchestrator --dry-run   # simulation : planifie sans rien changer
python -m src.agents.orchestrator             # selon config/autonomy.yaml (live = agit sur Shopify)
```

Agents : veille marché → catalogue → prix → finance → rapport. Garde-fous dans
`config/autonomy.yaml` (plafonds, `kill_switch`). Installation unique :
[`docs/owner_setup.md`](docs/owner_setup.md). Exécution quotidienne automatique :
[`automation/daily_run_prompt.md`](automation/daily_run_prompt.md).

## Règles clés

- **Définition du 33 %** : par défaut `markup` = gain / coût total (≈ 24,8 % du prix de vente). Pour une marge sur le prix de vente, mettre `target_mode: margin` dans `config/business.yaml`.
- **Plancher** = prix minimal du **scénario pessimiste** (coût produit +10 %, CAC +25 %, retours ×2) : la cible de 33 % tient même dans ce scénario.
- **Prix de vente** = 95 % de la médiane du marché si le plancher le permet (jamais sous le plancher, jamais au-dessus de 110 % du marché) : juste pour le client, sans brader.
- **Toutes les dépenses** sont comptées : produit, transport, douane, TPS à l'import et taxes sur la pub (si non inscrit), frais de change, emballage, pub, retours, rétrofacturations, colis perdus, service client, rabais, paiement, frais fixes mensuels.
- **Aucune donnée inventée** : une donnée manquante rejette le produit ; les paramètres de `config/` marqués `ASSUMPTION` doivent être remplacés par des valeurs réelles.
- Les prix sont **hors taxes de vente** (TPS/TVQ…).
- Rien n'est publié, acheté ni envoyé automatiquement.

## Structure

`config/` paramètres · `src/` code · `tests/` tests · `data/` données · `reports/` sorties · `docs/` checklists légale et de lancement.
