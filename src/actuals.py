"""Gain réel par produit vs cible (SPEC Phase 6).

orders.csv  : order_id,date,handle,price_paid,product_cost,shipping_cost,duties,packaging,payment_fees,refund_amount
ad_spend.csv: date,handle,spend
price_paid = montant hors taxes de vente. Les dates sont au format AAAA-MM-JJ.
"""
from pathlib import Path

import pandas as pd

ORDER_COLS = ["order_id", "date", "handle", "price_paid", "product_cost",
              "shipping_cost", "duties", "packaging", "payment_fees",
              "refund_amount"]
STOP_ORDERS = 30   # règle d'arrêt : >= 30 commandes sous la cible


def compute(orders: pd.DataFrame, ads: pd.DataFrame, cfg: dict, month=None) -> pd.DataFrame:
    missing = [c for c in ORDER_COLS if c not in orders.columns]
    if missing:
        raise ValueError(f"orders.csv : colonnes manquantes {missing}")
    num = ORDER_COLS[3:]
    orders = orders.copy()
    for c in num:
        orders[c] = pd.to_numeric(orders[c], errors="coerce").fillna(0.0)
    ads = ads.copy()
    ads["spend"] = pd.to_numeric(ads["spend"], errors="coerce").fillna(0.0)
    if month:
        orders = orders[orders["date"].astype(str).str.startswith(month)]
        ads = ads[ads["date"].astype(str).str.startswith(month)]

    b = cfg["business"]
    overhead = b["monthly_overhead"] / b["expected_orders_per_month"]
    g, mode = b["target_gain"], b["target_mode"]

    grp = orders.groupby("handle").agg(
        orders=("order_id", "nunique"),
        revenue=("price_paid", "sum"), refunds=("refund_amount", "sum"),
        product_cost=("product_cost", "sum"), shipping=("shipping_cost", "sum"),
        duties=("duties", "sum"), packaging=("packaging", "sum"),
        payment_fees=("payment_fees", "sum"),
    )
    grp["ad_spend"] = ads.groupby("handle")["spend"].sum().reindex(grp.index).fillna(0.0)
    grp["overhead"] = grp["orders"] * overhead
    grp["net_revenue"] = grp["revenue"] - grp["refunds"]
    grp["total_cost"] = grp[["product_cost", "shipping", "duties", "packaging",
                             "payment_fees", "ad_spend", "overhead"]].sum(axis=1)
    grp["gain"] = grp["net_revenue"] - grp["total_cost"]
    base = grp["total_cost"] if mode == "markup" else grp["net_revenue"]
    grp["gain_ratio"] = grp["gain"] / base.where(base > 0)
    grp["status"] = "OK"
    below = grp["gain_ratio"] < g
    grp.loc[below, "status"] = "SOUS LA CIBLE"
    grp.loc[below & (grp["orders"] >= STOP_ORDERS), "status"] = "PAUSE (règle d'arrêt)"
    total = grp.sum(numeric_only=True)
    total_base = total["total_cost"] if mode == "markup" else total["net_revenue"]
    grp.attrs["total_ratio"] = total["gain"] / total_base if total_base > 0 else float("nan")
    grp.attrs["total_gain"] = total["gain"]
    return grp.round(4).reset_index()


def write_report(path, result: pd.DataFrame, cfg: dict, label: str) -> None:
    g = cfg["business"]["target_gain"]
    tr = result.attrs.get("total_ratio")
    lines = [
        f"# Gain réel — {label}", "",
        f"Cible : {g*100:.0f} % (mode `{cfg['business']['target_mode']}`).",
        f"**Total : gain {result.attrs.get('total_gain', 0):.2f} $ — "
        f"{'n/d' if pd.isna(tr) else f'{tr*100:.1f} %'}** "
        f"({'OBJECTIF ATTEINT' if not pd.isna(tr) and tr >= g else 'sous la cible'}).", "",
        "| Produit | Commandes | Revenu net | Coût total | Pub | Gain | Gain % | Statut |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for _, r in result.iterrows():
        gr = "n/d" if pd.isna(r["gain_ratio"]) else f"{r['gain_ratio']*100:.1f} %"
        lines.append(
            f"| {r['handle']} | {int(r['orders'])} | {r['net_revenue']:.2f} | "
            f"{r['total_cost']:.2f} | {r['ad_spend']:.2f} | {r['gain']:.2f} | {gr} | {r['status']} |"
        )
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
