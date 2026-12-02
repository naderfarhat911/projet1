"""Évaluation complète des candidats : coûts -> plancher 33 % -> prix marché -> score."""
from pathlib import Path

import pandas as pd

from . import ingest, scenarios
from .filters import rejection_reasons
from .pricing import Costs, gain_ratio, market_positioned_price, min_price
from .scoring import score


def costs_for_row(row, cfg: dict) -> Costs:
    """Toutes les dépenses d'une commande (SPEC §4.1)."""
    c, b = cfg["costs"], cfg["business"]
    fx_fee = c.get("supplier_payment_fx_fee_rate", 0.0)
    product = row["unit_cost"] * (1 + fx_fee)
    shipping = row["shipping_cost"] * (1 + fx_fee)
    duties = row["duties"]
    registered = b.get("gst_registered", False)
    # Taxes non récupérables tant que l'entreprise n'est pas inscrite.
    import_tax = 0.0 if registered else (product + shipping + duties) * b.get("import_tax_rate", 0.0)
    ads = c["ads_cac"] * (1 + (0.0 if registered else c.get("ads_tax_rate", 0.0)))
    return Costs(
        product_cost=product,
        intl_shipping=shipping,
        duties_taxes_import=duties + import_tax,
        packaging=c["packaging"],
        ads_cac=ads,
        returns_allowance=c["returns_allowance"],
        chargeback_allowance=c["chargeback_allowance"],
        payment_fixed=c["payment_fixed"],
        overhead_per_order=b["monthly_overhead"] / b["expected_orders_per_month"],
        brokerage=c.get("brokerage", 0.0),
        lost_parcel_allowance=c.get("lost_parcel_allowance", 0.0),
        customer_service=c.get("customer_service", 0.0),
        payment_rate=c["payment_rate"],
        platform_rate=c["platform_rate"],
        discount_rate=c.get("discount_rate", 0.0),
    )


def evaluate(candidates: pd.DataFrame, cfg: dict):
    """Retourne (shortlist, rejected, all_evaluated)."""
    b = cfg["business"]
    g, mode = b["target_gain"], b["target_mode"]
    f = cfg["filters"]
    lo, hi = b["basket_range"]
    tol, pos = b["market_tolerance"], b.get("market_position", 0.95)

    rows = []
    for _, row in candidates.iterrows():
        reasons = rejection_reasons(row, f)
        out = row.to_dict()
        out.update(price_nominal=None, price_floor=None, price_listed=None,
                   market_ratio=None, gain_nominal=None, gain_pessimistic=None,
                   score=None)
        costs = pess = None
        if not reasons:
            costs = costs_for_row(row, cfg)
            pess = scenarios.from_config(costs, cfg["costs"])
            try:
                out["price_nominal"] = round(min_price(costs, g, mode), 2)
                # Plancher : la cible tient même dans le scénario pessimiste.
                out["price_floor"] = round(min_price(pess, g, mode), 2)
            except ValueError as e:
                reasons.append(f"calcul de prix impossible : {e}")
        if not reasons:
            market = row["market_median_price"]
            if pd.isna(market):
                reasons.append("donnée manquante : market_median_price")
            else:
                p = market_positioned_price(out["price_floor"], market, pos, tol)
                if p is None:
                    reasons.append(
                        f"prix requis {out['price_floor']:.2f} $ > plafond marché {market * tol:.2f} $"
                    )
                else:
                    out["price_listed"] = p
                    out["market_ratio"] = round(p / market, 3)
                    out["gain_nominal"] = round(gain_ratio(costs, p, mode), 4)
                    out["gain_pessimistic"] = round(gain_ratio(pess, p, mode), 4)
                    if not (lo <= p <= hi):
                        reasons.append(f"prix {p:.2f} $ hors plage de panier [{lo}, {hi}]")
        if not reasons:
            out["score"] = score(
                pd.Series(out), f["weights"], f["max_ship_days"], row["market_median_price"] * tol,
            )
            out["unit_costs"] = costs.__dict__.copy()
        out["reasons"] = " ; ".join(reasons)
        out["passed"] = not reasons
        rows.append(out)

    all_df = pd.DataFrame(rows)
    if all_df.empty:
        return all_df, all_df, all_df
    passed = all_df[all_df["passed"]].sort_values("score", ascending=False)
    short = passed.head(f["max_shortlist"]).reset_index(drop=True)
    overflow = passed.iloc[f["max_shortlist"]:].copy()
    overflow["reasons"] = f"hors du top {f['max_shortlist']} (score inférieur)"
    rejected = pd.concat([all_df[~all_df["passed"]], overflow], ignore_index=True)
    return short, rejected, all_df


def build_all(raw_dir, data_dir, reports_dir, cfg: dict):
    """Ingestion -> évaluation -> fichiers de sortie. Retourne (cand, short, rejected, all)."""
    from . import report, shopify  # import local : évite un cycle

    data, reports = Path(data_dir), Path(reports_dir)
    data.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    cand = ingest.build_candidates(raw_dir, cfg["business"], cfg["filters"])
    cand.to_csv(data / "candidates.csv", index=False)
    short, rejected, all_df = evaluate(cand, cfg)
    drop = ["unit_costs"]
    short.drop(columns=drop, errors="ignore").to_csv(data / "shortlist.csv", index=False)
    rejected.drop(columns=drop, errors="ignore").to_csv(reports / "rejected.csv", index=False)
    report.write_launch_batch(reports / "launch_batch.md", short, rejected, cfg)
    if not short.empty:
        shopify.to_shopify(short).to_csv(reports / "shopify_import.csv", index=False)
    return cand, short, rejected, all_df
