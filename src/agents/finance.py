"""Agent finance : mesure le gain réel par produit à partir des ventes de la
boutique et applique la règle d'arrêt (pause automatique sous 33 %)."""
from datetime import timedelta

from ..pricing import Costs

NAME = "finance"


def compute(orders, products: dict, cfg: dict) -> dict:
    g, mode = cfg["business"]["target_gain"], cfg["business"]["target_mode"]
    res = {}
    for o in orders:
        prod = products.get(o["handle"])
        if prod is None:
            continue  # produit non géré par les agents
        c = Costs(**prod["unit_costs"])
        q = o["quantity"]
        r = res.setdefault(o["handle"], {"orders": set(), "units": 0, "revenue": 0.0,
                                         "refund": 0.0, "cost": 0.0})
        r["orders"].add(o["order_id"])
        r["units"] += q
        r["revenue"] += o["revenue"]
        r["refund"] += o["refund"]
        # Coûts estimés à partir du modèle unitaire (toutes dépenses incluses).
        r["cost"] += q * c.fixed + c.rate * o["revenue"]
    for r in res.values():
        r["orders"] = len(r["orders"])
        net = r["revenue"] - r["refund"]
        r["gain"] = net - r["cost"]
        base = r["cost"] if mode == "markup" else net
        r["ratio"] = r["gain"] / base if base > 0 else None
        r["ok"] = r["ratio"] is not None and r["ratio"] >= g
    return res


def write_report(path, res: dict, cfg: dict, date_label: str) -> None:
    g = cfg["business"]["target_gain"]
    tot_gain = sum(r["gain"] for r in res.values())
    tot_cost = sum(r["cost"] for r in res.values())
    lines = [f"# Gain réel (estimé) — {date_label}", "",
             f"Cible : {g*100:.0f} %. Coûts estimés à partir du modèle unitaire ; "
             "remplacés par les coûts réels quand les connecteurs fournisseur / pub seront actifs.", "",
             f"**Total : gain {tot_gain:.2f} $"
             + (f" — {tot_gain / tot_cost * 100:.1f} % du coût**" if tot_cost > 0 else "**"), "",
             "| Produit | Commandes | Revenu net | Coût | Gain | Gain % | Statut |",
             "|---|---|---|---|---|---|---|"]
    for h, r in sorted(res.items()):
        pct = "n/d" if r["ratio"] is None else f"{r['ratio']*100:.1f} %"
        lines.append(f"| {h} | {r['orders']} | {r['revenue'] - r['refund']:.2f} | {r['cost']:.2f} | "
                     f"{r['gain']:.2f} | {pct} | {'OK' if r['ok'] else 'SOUS LA CIBLE'} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(ctx) -> None:
    fin = ctx.auto["finance"]
    if not ctx.state.products:
        return
    since = ctx.now - timedelta(days=fin["lookback_days"])
    try:
        orders = ctx.store.list_orders(since)
    except Exception as e:
        ctx.escalate(NAME, f"lecture des commandes impossible : {e}")
        return
    res = compute(orders, ctx.state.products, ctx.cfg)
    write_report(ctx.paths["reports"] / "actuals_auto.md", res, ctx.cfg, ctx.now.date().isoformat())
    for h, r in res.items():
        prod = ctx.state.products[h]
        if r["ok"] or prod["status"] != "ACTIVE" or r["orders"] < fin["stop_rule_min_orders"]:
            continue
        reason = (f"gain réel {r['ratio']*100:.1f} % < cible après {r['orders']} commandes"
                  if r["ratio"] is not None else "gain réel non calculable")
        ok = ctx.act(NAME, "pause_product", h, {"reason": reason},
                     lambda p=prod: ctx.store.set_status(p["id"], "DRAFT") or True)
        if ok:
            prod["status"] = "DRAFT"
            prod["paused_reason"] = reason
        ctx.escalate(NAME, f"règle d'arrêt : {reason}", h)
    ctx.info(NAME, f"{len(orders)} lignes de commande analysées")
