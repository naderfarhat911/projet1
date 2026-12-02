# Installation unique par le propriétaire

Après ces étapes, les agents gèrent tout seuls : veille marché, sélection,
prix, mise en vente, pauses, suivi du gain réel et rapports. Ces étapes ne
peuvent pas être faites par un agent : elles engagent votre identité légale,
vos comptes bancaires et votre responsabilité.

Durée estimée : une demi-journée, une seule fois.

## A. Légal et argent (obligatoire)
- [ ] Immatriculer l'entreprise (nom, numéro d'entreprise)
- [ ] S'inscrire à la TPS/TVQ (recommandé dès le départ : les taxes payées à l'import
      et sur la pub deviennent récupérables → puis `gst_registered: true` dans `config/business.yaml`)
- [ ] Compte bancaire d'entreprise
- [ ] **Carte de crédit dédiée avec limite** (ou prépayée) = plafond de dépense
      absolu pour fournisseurs et pub. Montant = `spend_caps.monthly_total` dans `config/autonomy.yaml`.

## B. Boutique (une fois)
- [ ] Créer la boutique Shopify (devise CAD, langue française + anglaise)
- [ ] Activer Shopify Payments ; configurer les taxes canadiennes
- [ ] Publier les pages légales FR/EN (modèles Shopify + `docs/legal_checklist.md`)
- [ ] Installer DSers ou CJ Dropshipping, y enregistrer la carte dédiée et
      **activer la commande automatique au fournisseur** et la synchronisation du suivi
      (c'est ce qui rend l'exécution des commandes automatique)
- [ ] Activer les notifications d'expédition Shopify (suivi envoyé au client automatiquement)
- [ ] Shopify → Paramètres → Applications → Développer des applications → créer une
      application avec les accès `read_products`, `write_products`, `read_orders`.
      Copier le jeton d'accès Admin.

## C. Donner l'accès aux agents (une fois)
- [ ] Dans la session Claude Code : fournir le jeton Shopify par le formulaire
      sécurisé de l'environnement (jamais dans le chat ni dans le code).
- [ ] Définir `SHOPIFY_STORE=ma-boutique.myshopify.com` dans les variables de l'environnement
- [ ] Mettre `mode: live` dans `config/autonomy.yaml`
- [ ] Activer la tâche planifiée quotidienne (`automation/daily_run_prompt.md`)

## D. Publicité (une fois, phase 1)
- [ ] Créer une campagne Meta/Google « catalogue Shopify » avec un **budget quotidien
      fixe** = `spend_caps.daily_ad_budget`. L'agent pub automatique (lecture des dépenses
      réelles, ajustement des budgets) arrive en phase 2.

## Ensuite
Vous ne faites rien. Vous lisez `reports/agents_AAAA-MM-JJ.md` (hebdomadaire, ou
immédiatement s'il y a un signalement). Pour tout arrêter : `kill_switch: true`
dans `config/autonomy.yaml`.
