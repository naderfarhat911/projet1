# Tâche planifiée quotidienne — instruction pour l'agent Claude Code

Cette instruction est exécutée automatiquement chaque jour par une tâche
planifiée Claude Code dans ce dépôt (branche de travail du projet). Le
propriétaire n'intervient pas : il lit seulement le rapport.

## 1. Recherche de marché (le lundi, ou si `data/raw/` est vide)

Objectif : produire un export frais `data/raw/AAAA-MM-JJ_<source>_<categorie>.csv`
au format de `data/templates/candidates_template.csv`.

1. Catégories : celles de `config/filters.yaml` → `categories` si présent,
   sinon maison, cuisine, animaux, sport/plein air, bureau, auto, organisation.
2. Pour chaque catégorie, relever le classement des meilleures ventes au Canada
   (Amazon.ca « Best Sellers », classements AliExpress) **rangs 11 à 20**, par
   consultation normale de pages publiques, à faible volume, sans contourner
   aucune protection et en respectant les conditions d'utilisation des sites.
3. Pour chaque produit : trouver une offre fournisseur équivalente (AliExpress,
   CJ Dropshipping…) et relever prix unitaire, devise, frais et délai de
   livraison vers le Canada, note et ancienneté du fournisseur, nombre de
   commandes, poids.
4. `market_median_price` : médiane des prix (hors taxes, livraison incluse)
   d'au moins 3 offres concurrentes vendues au Canada pour un produit équivalent.
5. `regulated`, `brand_ip`, `fragile`, `seasonal_risk` : `true` au moindre doute.
6. `description_fr` / `description_en` : 2–4 phrases **uniquement** à partir des
   caractéristiques affichées par le fournisseur (matériaux, dimensions,
   contenu). Aucune promesse de santé, de performance ou de délai.
7. **Ne jamais inventer une valeur.** Laisser vide si inconnue (le produit sera
   rejeté automatiquement, c'est voulu).
8. Ajouter une ligne par source dans `data/sources_log.md` (date, URL, méthode).

## 2. Exécuter les agents

```bash
pip install -q -r requirements.txt
python -m pytest -q            # si un test échoue : NE PAS lancer les agents, signaler
python -m src.agents.orchestrator
```

## 3. Sauvegarder

Commiter `data/`, `reports/` et pousser sur la branche de travail. Ne jamais
modifier `config/autonomy.yaml`, `config/business.yaml` ni les garde-fous :
seul le propriétaire les change.

## 4. Signaler

Terminer par un résumé de 5 lignes maximum : produits en vente, changements de
prix, pauses, gain réel estimé, et **les signalements** de l'orchestrateur
(lignes `!`). S'il y a des signalements, envoyer une notification au propriétaire.

## Interdits

- Dépenser, commander, publier ou changer un prix **hors** de l'orchestrateur et
  de ses garde-fous.
- Contacter des clients ou fournisseurs, envoyer des courriels.
- Baisser la cible de 33 % ou la tolérance de prix.
