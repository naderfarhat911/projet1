"""Évaluation complète des candidats : coûts -> prix -> viabilité -> score."""
import pandas as pd

from . import scenarios
from .filters import rejection_reasons
from .pricing import Costs, gain_ratio, listed_price, min_price
from .scoring import score


def costs_for_row(row, cfg: dict) -> Costs:
    c, b = cfg["costs"], cfg["business"]
    overhead = b["monthly_overhead"] / b["expected_orders_per_month"]
    return Costs(
        product_cost=row["unit_cost"],
        intl_shipping=row["shipping_cost"],
        duties_taxes_import=row["duties"],
        packaging=c["packaging"],
        ads_cac=c["ads_cac"],
        returns_allowance=c["returns_allowance"],
        chargeback_allowance=c["chargeback_allowance"],
        payment_fixed=c["payment_fixed"],
        overhead_per_order=overhead,
        payment_rate=c["payment_rate"],
        platform_rate=c["platform_rate"],
    )


def evaluate(candidates: pd.DataFrame, cfg: dict):
    """Retourne (shortlist, rejected, all_evaluated)."""
    g = cfg["business"]["target_gain"]
    mode = cfg["business"]["target_mode"]
    f = cfg["filters"]
    lo, hi = cfg["business"]["basket_range"]
    tol = cfg["business"]["market_tolerance"]

    rows = []
    for _, row in candidates.iterrows():
        reasons = rejection_reasons(row, f)
        out = row.to_dict()
        out.update(price_nominal=None, price_listed=None,
                   gain_nominal=None, gain_pessimistic=None, score=None)
        if not reasons:
            costs = costs_for_row(row, cfg)
            pess = scenarios.from_config(costs, cfg["costs"])
            try:
                out["price_nominal"] = round(min_price(costs, g, mode), 2)
                # Le prix listé protège la cible dans le scénario pessimiste.
                out["price_listed"] = listed_price(pess, g, mode)
                out["gain_nominal"] = round(gain_ratio(costs, out["price_listed"], mode), 4)
                out["gain_pessimistic"] = round(gain_ratio(pess, out["price_listed"], mode), 4)
            except ValueError as e:
                reasons.append(f"calcul de prix impossible : {e}")
        if not reasons:
            p = out["price_listed"]
            market = row["market_median_price"]
            if pd.isna(market):
                reasons.append("donnée manquante : market_median_price")
            elif p > market * tol:
                reasons.append(
                    f"prix requis {p:.2f} $ > plafond marché {market * tol:.2f} $"
                )
            if not (lo <= p <= hi):
                reasons.append(f"prix {p:.2f} $ hors plage de panier [{lo}, {hi}]")
        if not reasons:
            out["score"] = score(
                pd.Series(out), f["weights"], f["max_ship_days"],
                row["market_median_price"] * tol,
            )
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
