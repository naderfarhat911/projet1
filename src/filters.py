"""Filtres éliminatoires (SPEC §5.3). Retourne la liste des raisons de rejet."""
import pandas as pd


def _missing(row, cols):
    return [c for c in cols if pd.isna(row[c])]


def rejection_reasons(row, f: dict) -> list:
    reasons = []
    need = ["supplier_rating", "orders", "supplier_age_years", "ship_days",
            "weight_g", "unit_cost", "shipping_cost"]
    for c in _missing(row, need):
        reasons.append(f"donnée manquante : {c}")

    def bad(col, cond):
        return not pd.isna(row[col]) and cond(row[col])

    if f.get("exclude_regulated") and row["regulated"]:
        reasons.append("produit réglementé (Santé Canada / certification)")
    if f.get("exclude_brand_ip") and row["brand_ip"]:
        reasons.append("marque / propriété intellectuelle")
    if f.get("exclude_fragile") and row["fragile"]:
        reasons.append("produit fragile")
    if f.get("exclude_seasonal_risk") and row["seasonal_risk"]:
        reasons.append("risque saisonnier")
    if bad("supplier_rating", lambda v: v < f["min_supplier_rating"]):
        reasons.append(f"note fournisseur < {f['min_supplier_rating']}")
    if bad("orders", lambda v: v < f["min_orders"]):
        reasons.append(f"commandes < {f['min_orders']}")
    if bad("supplier_age_years", lambda v: v < f["min_supplier_age_years"]):
        reasons.append(f"ancienneté fournisseur < {f['min_supplier_age_years']} ans")
    if bad("ship_days", lambda v: v > f["max_ship_days"]):
        reasons.append(f"livraison > {f['max_ship_days']} jours")
    if bad("weight_g", lambda v: v > f["max_weight_g"]):
        reasons.append(f"poids > {f['max_weight_g']} g")
    return reasons
