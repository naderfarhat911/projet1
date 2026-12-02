# SPEC — Vente en ligne au Canada de produits sourcés (AliExpress / Alibaba)

> Fichier de spécification destiné à Claude Code. Il décrit le but, les règles
> financières, les choix de plateforme, le pipeline de sélection des produits et
> les tâches à exécuter, avec des critères d'acceptation vérifiables.
> Langue du projet : français (code et identifiants en anglais, contenus en français).
> Dernière mise à jour : 2026-12-02.

---

## 1. Objectif

Mettre en place une activité de vente en ligne au Canada de produits achetés
chez des fournisseurs AliExpress / Alibaba (ou agents équivalents), avec :

1. **Sélection** : prendre les produits classés **du rang 11 au rang 20** des
   meilleures ventes (donc ceux qui suivent le top 10), dans des catégories
   vendables au Canada.
2. **Rentabilité** : chaque produit vendu doit atteindre un **gain net de 33 %**
   après *tous* les achats et dépenses (voir §4 pour la définition exacte).
3. **Vente** : boutique en ligne fonctionnelle, légale au Canada (taxes,
   bilinguisme, conformité), avec un processus de commande à livraison.
4. **Prix juste** : prix aligné sur le marché canadien (ni plus cher, ni
   bradé), le 33 % étant un **plancher** et non le prix de vente (§4.5).
5. **Autonomie totale** : après une installation unique par le propriétaire
   (`docs/owner_setup.md`), des agents font tout seuls la veille marché, la
   sélection, la tarification, la mise en vente, les pauses, le suivi du gain
   réel et les rapports, à l'intérieur de garde-fous fixés une fois (§14).

### Hors périmètre (pour l'instant)
- Vente en magasin physique, B2B/gros, marketplaces hors Canada.
- Marque privée avec production sur mesure (à reconsidérer après validation).

---

## 2. Hypothèses à confirmer (valeurs par défaut utilisées si non précisé)

| # | Hypothèse | Valeur par défaut | À confirmer |
|---|-----------|-------------------|-------------|
| H1 | Définition du « 33 % » | **Gain net = 33 % du coût total** (achat + toutes dépenses). Équivaut à ≈ 24,8 % de marge nette sur le prix de vente. | Oui — si 33 % doit être une marge sur le prix de vente, changer `TARGET_MODE` (§4.3) |
| H2 | Le 33 % se mesure | Par produit **et** en cumulatif mensuel | Oui |
| H3 | Province de l'entreprise | Québec (boutique bilingue, français obligatoire) | Oui |
| H4 | Modèle d'approvisionnement | Dropshipping (aucun inventaire) au départ ; stock local si un produit se vend bien | Oui |
| H8 | Niveau d'autonomie | Agents autonomes dans des garde-fous ; propriétaire = installation unique + lecture des rapports | Non (demandé) |
| H5 | Budget de démarrage | À définir par le propriétaire (`config/business.yaml`) | Oui |
| H6 | Devise | CAD, prix affichés hors taxes ou taxes incluses selon la plateforme | Non |
| H7 | Source du classement des ventes | Voir §5.2 (plusieurs sources croisées) | Non |

---

## 3. Choix de plateforme de vente

### 3.1 Comparatif

| Critère | **Shopify (boutique propre)** | **Amazon.ca (FBM/FBA)** | Autres (Etsy, eBay.ca, Walmart.ca) |
|---|---|---|---|
| Frais plateforme | Abonnement mensuel + ~2,9 % + 0,30 $ par paiement (à vérifier selon plan) | Frais d'abonnement vendeur + commission de référence (souvent ≈ 8–15 % selon catégorie) + frais FBA si utilisé | Variable, souvent 6–15 % |
| Dropshipping direct AliExpress → client | Permis et courant | **Très restreint** : Amazon exige que le vendeur soit le vendeur officiel, sans facture/emballage d'un tiers | Souvent restreint |
| Contrôle de la marque / client / marketing | Total | Faible (le client est à Amazon) | Faible |
| Trafic | À acheter (pubs) ou organique | Trafic existant | Trafic existant |
| Atteindre 33 % de gain | Réaliste si le coût d'acquisition est maîtrisé | Difficile : commission + FBA + délais de livraison exigés | Moyen |
| Rapidité de mise en marché | Rapide (jours) | Lente (approbations de catégories, exigences de livraison) | Moyenne |

### 3.2 Décision recommandée

**Phase 1 : Shopify** (boutique propre), avec fournisseur de dropshipping
intégré (DSers/AliExpress, CJ Dropshipping, Zendrop ou équivalent) en
privilégiant les **entrepôts situés au Canada ou aux États-Unis** pour des
délais de livraison acceptables.

**Phase 2 (optionnelle)** : Amazon.ca *seulement* pour les produits validés en
Phase 1, avec stock réel (FBA/FBM), après recalcul des marges selon §4.

> Tâche d'acceptation : Claude Code doit conserver cette décision dans
> `config/platform.yaml` et justifier tout changement par un recalcul chiffré.

---

## 4. Modèle financier (règle des 33 %)

### 4.1 Coûts à inclure par commande (toutes valeurs en CAD)

| Variable | Description |
|---|---|
| `product_cost` | Prix d'achat unitaire fournisseur (converti en CAD au taux du jour + marge de sécurité de change) |
| `intl_shipping` | Expédition fournisseur → client ou → entrepôt |
| `duties_taxes_import` | Droits de douane + taxes à l'importation, si non inclus dans l'expédition (DDP) |
| `packaging` | Emballage / marque / inserts |
| `ads_cac` | Coût d'acquisition client moyen par commande (publicité) |
| `returns_allowance` | Provision pour retours/remboursements (en % du prix ou $ fixe) |
| `chargeback_allowance` | Provision pour rétrofacturations |
| `payment_fixed` | Frais fixes de paiement (ex. 0,30 $) |
| `payment_rate` | Frais de paiement en % du prix de vente (ex. 2,9 %) |
| `platform_rate` | Commission plateforme en % (0 pour Shopify hors frais de transaction externes) |
| `overhead_per_order` | Frais fixes mensuels répartis par commande (abonnement Shopify, applications, domaine, comptable, outils) |
| `brokerage` | Courtage douanier par colis (0 si expédition DDP) |
| `lost_parcel_allowance` | Provision colis perdus / endommagés à renvoyer |
| `customer_service` | Outils et temps de service client par commande |
| `discount_rate` | Rabais et codes promo moyens (% du prix, ajouté à `r`) |
| frais de change fournisseur | `supplier_payment_fx_fee_rate` appliqué au coût produit et au transport (carte en devise étrangère) |
| TPS à l'importation | Non récupérable tant que l'entreprise n'est pas inscrite (`gst_registered: false`) : ajoutée aux droits |
| Taxes sur la publicité | TPS+TVQ facturées sur la pub, non récupérables si non inscrit : ajoutées au CAC |

Non inclus (hors gain d'exploitation) : impôt sur le revenu, rémunération du
propriétaire. Les valeurs de `config/costs.yaml` sont des hypothèses ;
l'agent finance compare au réel.

Les taxes de vente perçues (TPS/TVH/TVQ/TVP) **ne sont pas** du revenu : elles
sont exclues du prix `P` ci-dessous et remises aux autorités.

### 4.2 Formule

Soit :
- `F = product_cost + intl_shipping + duties_taxes_import + packaging + ads_cac + returns_allowance + chargeback_allowance + payment_fixed + overhead_per_order`
- `r = payment_rate + platform_rate` (frais proportionnels au prix)
- `g = 0.33` (cible de gain)

Coût total de la commande : `C = F + r × P`
Gain : `P − C`

**Mode `markup` (valeur par défaut, H1)** : gain = `g × C`

```
P_min = ((1 + g) × F) / (1 − (1 + g) × r)
```

**Mode `margin`** : gain = `g × P`

```
P_min = F / (1 − r − g)
```

Le prix affiché final = `P_min` arrondi vers le haut à un prix psychologique
(`.99` / `.95`), vérifié ensuite pour s'assurer que le gain réel ≥ 33 %.

### 4.3 Exemple chiffré (valeurs **illustratives**, à remplacer par les vraies)

`product_cost 8,00 + intl_shipping 4,00 + packaging 0,50 + ads_cac 10,00 + returns 1,50 + payment_fixed 0,30 = F = 24,30 $`, `r = 2,9 %`, mode `markup` :

```
P_min = (1,33 × 24,30) / (1 − 1,33 × 0,029) = 32,32 / 0,9614 ≈ 33,62 $
C = 24,30 + 0,029 × 33,62 ≈ 25,28 $ ; gain = 8,34 $ = 33,0 % de C ≈ 24,8 % de P
```

### 4.4 Règle de décision par produit (« porte de viabilité »)

Un produit n'est **vendable** que si **toutes** les conditions sont vraies :

1. `P_min` ≤ prix de marché plausible au Canada pour un produit équivalent
   (médiane des concurrents trouvés, tolérance configurable, ex. ≤ 110 % de la médiane).
2. `P_min` dans la plage cible de panier (ex. 20–80 $ CAD, configurable).
3. Les coûts reposent sur des **devis réels** (échantillon commandé ou prix
   fournisseur vérifié), pas seulement sur le prix affiché.
4. Le gain simulé reste ≥ 33 % dans un **scénario pessimiste** (coût produit
   +10 %, CAC +25 %, retours ×2). Sinon : rejeté ou prix remonté.

Si le prix requis est trop élevé par rapport au marché, **le produit est
rejeté** — on ne baisse jamais la cible de 33 % pour « sauver » un produit.

### 4.5 Positionnement prix : juste pour le client, payant pour le propriétaire

- **Plancher** = prix minimal qui donne 33 % dans le scénario pessimiste.
- **Cible** = `market_position` × médiane du marché (défaut 95 % : un peu moins
  cher que la concurrence, sans la brader).
- **Plafond** = `market_tolerance` × médiane (défaut 110 %).
- Prix de vente = max(plancher, cible), arrondi à `.99`, sans dépasser le plafond.
  Plancher > plafond → produit rejeté.

Conséquence : quand les coûts le permettent, le gain réel dépasse 33 % (on ne
laisse pas d'argent sur la table) ; le client paie toujours un prix proche ou
sous le marché ; on ne lance jamais une guerre de prix.

---

## 5. Sélection des produits (rang 11 à 20)

### 5.1 Principe

Pour chaque catégorie/source, construire le classement des meilleures ventes,
**exclure les rangs 1–10** (marché saturé, concurrence maximale) et retenir les
**rangs 11–20**, puis appliquer les filtres ci-dessous. Viser un lot final
d'environ **10 produits** retenus (peut en demander davantage au départ car des
produits seront rejetés par les filtres).

### 5.2 Sources de classement (croiser au moins deux)

- Classements « Best Sellers » d'Amazon.ca (signal de demande au Canada).
- Classements de ventes/commandes AliExpress (catégories, « Bestselling »).
- Tendances Google (Google Trends, région Canada).
- Outils de recherche produit (Minea, Sell The Trend, Pexda, Shopify trends, etc.) — selon abonnements disponibles.
- Boutiques Shopify concurrentes (prix, avis, publicités actives via bibliothèques publiques de publicités).

Règles : utiliser les API officielles, exports de données ou saisie manuelle.
**Ne pas** contourner les protections anti-robots ni violer les conditions
d'utilisation des sites. Si une source n'est pas accessible, le noter dans
`data/sources_log.md` et proposer un export manuel.

### 5.3 Filtres éliminatoires (par défaut, configurables dans `config/filters.yaml`)

| Filtre | Règle |
|---|---|
| Légalité Canada | Interdits/réglementés exclus (voir §7) : produits de santé, cosmétiques non conformes, jouets/produits pour bébés sans conformité, électronique sans certification, armes, imitations de marques, etc. |
| Propriété intellectuelle | Aucune marque, personnage ou design protégé |
| Fournisseur | Note ≥ 4,6/5 ; ≥ 1 000 commandes ; ancienneté ≥ 2 ans ; avis récents positifs |
| Délai de livraison | ≤ 12 jours ouvrables vers le Canada (idéalement entrepôt CA/US) |
| Poids/volume | Poids ≤ 1 kg, petit colis (limite les coûts d'expédition) |
| Fragilité/retours | Faible risque de casse, tailles/ajustements simples (éviter vêtements à tailles multiples au départ) |
| Marge | Passe la porte de viabilité §4.4 |
| Différenciation | Possibilité d'un angle (bundle, emballage, contenu, bilinguisme) |
| Saisonnalité | Pas de produit dont la demande s'effondre dans les 60 jours |

### 5.4 Score de priorisation (0–100)

`score = 30×marge_pessimiste_norm + 20×demande_CA_norm + 15×(1−concurrence_norm) + 15×fiabilité_fournisseur + 10×délai + 10×différenciation`

Les 10 meilleurs scores parmi les produits ayant passé les filtres forment le
**lot de lancement**.

---

## 6. Processus opérationnel (commande → livraison)

Tout est automatique après l'installation unique :

1. Client commande sur Shopify (paiement Shopify Payments / PayPal).
2. Commande transmise **automatiquement** au fournisseur par DSers/CJ (commande auto, carte dédiée à plafond).
3. Suivi synchronisé automatiquement ; Shopify envoie le numéro de suivi au client (bilingue).
4. Service client : FAQ et réponses automatiques FR/EN (phase 1) ; agent de service client (phase 2).
5. Retours/remboursements : politique publiée ; remboursements sous un seuil traités automatiquement (phase 2), au-delà signalés.
6. Comptabilité : l'agent finance mesure chaque jour le gain réel vs 33 % et met en pause les produits non rentables.

---

## 7. Conformité Canada (à valider avec comptable/juriste — pas un avis juridique)

- **Taxes de vente** : TPS/TVH/TVQ/TVP selon province du client ; seuil d'inscription (30 000 $ de ventes sur 4 trimestres consécutifs, pour la TPS/TVH — à vérifier). Configurer les taxes dans Shopify.
- **Importation** : droits de douane et taxes selon la nature du produit et la valeur ; courtage ; la franchise « de minimis » courrier est limitée — **ne pas** s'y fier sans vérification. Privilégier l'expédition **DDP** ou entrepôt local.
- **Langue (Québec)** : site, fiches produits, factures et service en **français** (charte de la langue française) ; anglais en complément.
- **Sécurité des produits** : Loi sur la sécurité des produits de consommation (LCSPC), Santé Canada, étiquetage bilingue, exigences pour jouets/articles pour enfants, produits chimiques, électriques (certifications CSA/cUL/équivalent), cosmétiques et produits de santé.
- **Protection du consommateur** : politique de retour, prix tout compris, conditions de vente, politique de confidentialité (LPRPDE / Loi 25 au Québec), anti-pourriel (LCAP) pour les courriels marketing.
- **Entreprise** : structure légale, immatriculation, numéro d'entreprise, comptes bancaires/PayPal.
- **Publicité** : pas d'allégations trompeuses ni de faux avis ; mentions de délais de livraison honnêtes.

---

## 8. Architecture technique du dépôt (à créer)

```
projet1/
├── SPEC.md                    # ce fichier
├── README.md                  # démarrage rapide
├── config/
│   ├── business.yaml          # budget, province, taux de taxes, devise, g=0.33, TARGET_MODE
│   ├── platform.yaml          # décision de plateforme + paramètres de frais
│   ├── filters.yaml           # filtres §5.3
│   └── costs.yaml             # paramètres de coûts par défaut (CAC, retours, frais paiement…)
├── data/
│   ├── raw/                   # exports bruts des sources (CSV/JSON)
│   ├── candidates.csv         # produits rang 11–20 après collecte
│   ├── shortlist.csv          # produits ayant passé les filtres, avec score
│   └── sources_log.md         # sources utilisées, dates, limites
├── src/
│   ├── pricing.py             # formules §4 (fonctions pures, testées)
│   ├── scenarios.py           # scénario pessimiste §4.4
│   ├── ingest.py              # lecture des exports/APIs → candidates.csv
│   ├── filters.py             # application des filtres §5.3
│   ├── scoring.py             # score §5.4
│   ├── report.py              # génère rapports Markdown/CSV
│   └── agents/                # agents autonomes (§14)
│       ├── orchestrator.py    # exécute tous les agents, kill switch, mode dry_run/live
│       ├── context.py         # état (data/state.json), journal (data/journal.jsonl), garde-fous
│       ├── connectors.py      # Shopify Admin API + boutique en mémoire
│       ├── market_watch.py    # réévalue tout dès qu'une donnée marché entre
│       ├── catalog.py         # met en vente les produits retenus
│       ├── pricing_agent.py   # ajuste les prix, met en pause les non rentables
│       ├── finance.py         # gain réel, règle d'arrêt
│       └── reporting.py       # rapport au propriétaire
├── automation/
│   └── daily_run_prompt.md    # tâche planifiée quotidienne (recherche + agents)
├── tests/
│   ├── test_pricing.py
│   ├── test_scenarios.py
│   └── test_filters.py
├── reports/                   # rapports générés (shortlist, marges, décisions)
└── docs/
    ├── legal_checklist.md     # §7 transformé en liste à cocher
    └── launch_checklist.md    # mise en ligne Shopify
```

Stack : **Python 3.11+**, `pandas`, `pyyaml`, `pytest`. Aucune clé secrète dans
le dépôt (variables d'environnement, `.env` ignoré par git).

---

## 9. Plan de travail pour Claude Code

Chaque phase se termine par un commit et la vérification de ses critères.

### Phase 0 — Initialisation
- Créer l'arborescence §8, `README.md`, `.gitignore`, `requirements.txt`, configs avec valeurs par défaut.
- **Acceptation** : `pytest` s'exécute (même avec peu de tests) ; configs se chargent sans erreur.

### Phase 1 — Moteur de prix et de marge
- Implémenter `pricing.py` : `min_price(F, r, g, mode)`, `net_gain(P, costs)`, arrondi psychologique avec vérification du gain.
- Implémenter `scenarios.py` : scénario pessimiste (coût +10 %, CAC +25 %, retours ×2, paramétrable).
- **Acceptation** :
  - Tests unitaires : l'exemple §4.3 donne `P_min ≈ 33,62` et gain ≥ 33 % du coût total ; le mode `margin` donne un gain ≥ 33 % de P.
  - Propriété : pour toute combinaison valide, `gain(P_arrondi) ≥ g × base`.
  - Erreur explicite si `1 − (1+g)×r ≤ 0` (formule invalide).

### Phase 2 — Collecte et classement
- Implémenter `ingest.py` pour importer des exports CSV/JSON par source (schéma commun : `source, category, rank, title, url, supplier, supplier_rating, orders, unit_cost, shipping_cost, ship_days, weight_g, image_url`).
- Extraire les rangs 11–20 par catégorie/source ; dédoublonner les produits similaires entre sources.
- **Acceptation** : `data/candidates.csv` généré ; aucun produit de rang < 11 ou > 20 ; `sources_log.md` rempli.
- *Note : si les données ne sont pas accessibles automatiquement, fournir un gabarit CSV à remplir et poursuivre avec les exports.*

### Phase 3 — Filtres, viabilité et score
- Implémenter `filters.py` (§5.3) et `scoring.py` (§5.4) ; appliquer la porte de viabilité §4.4 avec prix de marché saisis/collectés.
- **Acceptation** : `data/shortlist.csv` contient ≤ 10 produits, chacun avec `P_min`, gain nominal, gain pessimiste, score, raison de rejet pour les exclus (dans `reports/rejected.csv`).

### Phase 4 — Rapport de décision
- `report.py` génère `reports/launch_batch.md` : tableau par produit (coûts, prix, gain, fournisseur, risques légaux, angle marketing, texte de fiche produit FR/EN).
- **Acceptation** : le rapport est lisible sans autre fichier, indique clairement les hypothèses non vérifiées.

### Phase 5 — Mise en ligne Shopify (guidée)
- Produire `docs/launch_checklist.md` : création de boutique, taxes, politiques, pages légales FR/EN, fournisseur connecté, paiements, suivi, pixel analytique, test de commande de bout en bout.
- Générer l'import CSV des produits au format Shopify (titres, descriptions FR/EN, prix, variantes, images).
- **Acceptation** : CSV valide au format d'import Shopify ; checklist complète avec cases à cocher.

### Phase 6 — Mesure et ajustement
- Script `src/actuals.py` : lit les commandes réelles + dépenses pub, calcule le gain réel par produit vs cible 33 % ; signale les produits < 33 % (augmenter le prix, renégocier, ou arrêter).
- **Acceptation** : rapport mensuel `reports/actuals_YYYY-MM.md`.

### Phase 7 — Agents autonomes (fait)
- Orchestrateur + agents veille marché, catalogue, prix, finance, rapport ; garde-fous `config/autonomy.yaml`.
- **Acceptation** : tests avec boutique en mémoire — respect des plafonds, dry_run sans effet, kill switch, plancher jamais franchi, pause automatique, signalements.

### Phase 8 — Mise en service
- Installation unique par le propriétaire (`docs/owner_setup.md`), validation du connecteur Shopify sur une boutique de développement, passage `mode: live`, activation de la tâche planifiée quotidienne.

### Phase 9 — Extension de l'autonomie
- Agent publicité (API Meta/Google : dépenses réelles → CAC réel, ajustement des budgets sous plafond).
- Agent fournisseur (API CJ/DSers : coûts réels, ruptures de stock, fournisseur de secours).
- Agent service client (réponses FR/EN, remboursements sous seuil).
- Recalibrage automatique de `costs.yaml` à partir du réel.

---

## 10. Indicateurs de succès (KPI)

| KPI | Cible |
|---|---|
| Gain net par produit | ≥ 33 % (selon définition H1) |
| Gain net cumulatif mensuel | ≥ 33 % |
| Délai de livraison moyen | ≤ 12 jours |
| Taux de retour/remboursement | ≤ 5–8 % |
| Taux de rétrofacturation | < 1 % |
| Coût d'acquisition (CAC) | ≤ valeur utilisée dans le calcul de prix |
| Réponse service client | ≤ 24 h |

**Règle d'arrêt** : un produit dont le gain réel reste < 33 % après 30 commandes
ou 3 semaines de publicité est mis en pause pour analyse (prix, CAC, fournisseur).

---

## 11. Risques principaux et mesures

| Risque | Mesure |
|---|---|
| CAC trop élevé (principal tueur de marge) | Tester en petit budget ; inclure CAC dans le prix dès le départ ; arrêter vite |
| Délais de livraison longs → retours/avis négatifs | Entrepôts CA/US ; afficher délais honnêtes |
| Qualité fournisseur | Commander un échantillon avant de lancer ; fournisseur de secours par produit |
| Variation des taux de change / prix fournisseur | Marge de sécurité de change ; revue de prix mensuelle |
| Droits de douane imprévus | DDP ou calcul explicite ; vérifier le code SH |
| Non-conformité (produit, langue, taxes) | Checklist §7 ; validation par un professionnel |
| Dépendance à une plateforme (suspension de compte) | Boutique propre ; ne pas concentrer sur un seul canal |
| Prix de marché inférieur au `P_min` | Rejeter le produit (règle §4.4) |

---

## 12. Questions ouvertes à trancher avant la Phase 2

1. Le « 33 % » est-il un **gain sur le coût total** (défaut) ou une **marge sur le prix de vente** ?
2. Budget de démarrage (échantillons + publicité + abonnements) ?
3. Province d'immatriculation et statut (entreprise individuelle / société) ?
4. Catégories préférées ou à éviter (maison, animaux, sport, gadgets, beauté…) ?
5. Outils/abonnements de recherche produit déjà disponibles ?
6. Boutique Shopify déjà créée ? Domaine déjà choisi ?

---

## 13. Instructions de travail pour Claude Code

- Lire ce fichier en entier avant chaque session ; ne pas modifier les décisions de §3 et §4 sans justification chiffrée.
- Ne jamais inventer de données de marché, de prix fournisseur ou de classements : toute valeur doit provenir d'une source tracée dans `data/sources_log.md` ou être marquée `ASSUMPTION`.
- Les calculs de prix et de marge sont des fonctions pures, testées ; toute modification de formule exige une mise à jour des tests.
- Les agents agissent seuls **uniquement** dans les garde-fous de `config/autonomy.yaml` ; ils ne modifient jamais ces garde-fous, la cible de 33 % ni la tolérance de prix. Toute situation hors garde-fous est signalée, pas exécutée.
- Pas de secrets dans le dépôt.
- Commits petits et descriptifs, un par tâche de phase.

---

## 14. Autonomie et agents

### 14.1 Principe
Le propriétaire fait une **installation unique** (`docs/owner_setup.md` : légal,
comptes, carte dédiée à plafond, jeton Shopify). Ensuite il ne touche à rien :
une tâche planifiée quotidienne (`automation/daily_run_prompt.md`) fait la
recherche de marché puis lance l'orchestrateur, sauvegarde l'état et produit
un rapport.

### 14.2 Agents

| Agent | Déclencheur | Fait tout seul | Signale au propriétaire |
|---|---|---|---|
| Recherche (LLM) | lundi / données absentes | relève rangs 11–20, offres fournisseur, prix marché, descriptions factuelles | sources inaccessibles |
| Veille marché | nouvelle donnée | réévalue coûts, plancher, prix, score | aucune donnée |
| Catalogue | produit retenu non en boutique | crée la fiche, met en vente (≤ plafonds) | description manquante → brouillon |
| Prix | chaque passage | rapproche le prix du marché par pas ≤ 15 %, jamais sous le plancher ; pause si non viable | chaque pause |
| Finance | chaque passage | gain réel par produit ; pause si < 33 % après 30 commandes | règle d'arrêt, lecture impossible |
| Rapport | hebdo ou si signalement | `reports/agents_AAAA-MM-JJ.md` | — |
| Exécution commandes | chaque commande | DSers/CJ commande auto + suivi (applications, pas de code) | — |

### 14.3 Garde-fous (fixés une fois par le propriétaire)
- `mode: dry_run | live` ; `kill_switch`.
- Plafonds : produits actifs, nouveaux produits par passage, variation de prix par passage.
- Plafond de dépense **physique** : carte dédiée à limite + budget pub quotidien fixe.
- Plancher 33 % (pessimiste) intouchable ; plafond prix = 110 % du marché.
- Tout est journalisé (`data/journal.jsonl`) et l'état est versionné (`data/state.json`).

### 14.4 Ce qui reste au propriétaire (non délégable)
Identité légale et fiscale, ouverture des comptes, carte de paiement et ses
limites, acceptation des conditions des plateformes, réponse aux signalements
graves (litige, mise en demeure, rappel de produit). Le reste est automatique.
