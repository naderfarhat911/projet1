"""Interface en ligne de commande.

    python -m src.cli build                 # ingestion -> filtres -> score -> rapport -> CSV Shopify
    python -m src.cli price --cost 8 --shipping 4   # prix minimal pour un produit
    python -m src.cli actuals --orders data/orders.csv --ads data/ad_spend.csv [--month 2026-12]
"""
import argparse
from pathlib import Path

import pandas as pd

from . import actuals as act
from . import pipeline
from .config import ROOT, load_config
from .pricing import gain_ratio, listed_price, market_positioned_price, min_price
from .scenarios import from_config


def cmd_build(a):
    cfg = load_config(a.config_dir)
    cand, short, rejected, _ = pipeline.build_all(a.raw_dir, a.data_dir, a.reports_dir, cfg)
    print(f"{len(cand)} candidats (rangs {cfg['filters']['rank_min']}-"
          f"{cfg['filters']['rank_max']}) -> {len(short)} retenus, {len(rejected)} rejetés")


def cmd_price(a):
    cfg = load_config(a.config_dir)
    if a.cac is not None:
        cfg["costs"]["ads_cac"] = a.cac
    b = cfg["business"]
    costs = pipeline.costs_for_row(
        {"unit_cost": a.cost, "shipping_cost": a.shipping, "duties": a.duties}, cfg)
    g, mode = b["target_gain"], b["target_mode"]
    pess = from_config(costs, cfg["costs"])
    floor = min_price(pess, g, mode)
    print(f"Coûts fixes par commande (toutes dépenses) : {costs.fixed:.2f} $ ; "
          f"frais proportionnels : {costs.rate*100:.1f} %")
    print(f"Prix minimal nominal : {min_price(costs, g, mode):.2f} $")
    print(f"Plancher 33 % (scénario pessimiste) : {floor:.2f} $")
    if a.market is not None:
        p = market_positioned_price(floor, a.market, b["market_position"], b["market_tolerance"])
        if p is None:
            print(f"NON VIABLE : plancher > plafond marché ({a.market * b['market_tolerance']:.2f} $)")
            return
    else:
        p = listed_price(pess, g, mode)
        print("(sans --market : prix = plancher arrondi)")
    print(f"Prix de vente : {p:.2f} $")
    print(f"Gain nominal : {gain_ratio(costs, p, mode)*100:.1f} %  |  "
          f"pessimiste : {gain_ratio(pess, p, mode)*100:.1f} %  (mode {mode})")


def cmd_actuals(a):
    cfg = load_config(a.config_dir)
    orders = pd.read_csv(a.orders, dtype={"order_id": str})
    ads = pd.read_csv(a.ads) if a.ads and Path(a.ads).exists() else pd.DataFrame(columns=["date", "handle", "spend"])
    res = act.compute(orders, ads, cfg, a.month)
    label = a.month or "toutes périodes"
    out = Path(a.reports_dir) / f"actuals_{a.month or 'all'}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    act.write_report(out, res, cfg, label)
    print(f"Rapport écrit : {out}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="src.cli")
    p.add_argument("--config-dir", default=str(ROOT / "config"))
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build")
    b.add_argument("--raw-dir", default=str(ROOT / "data" / "raw"))
    b.add_argument("--data-dir", default=str(ROOT / "data"))
    b.add_argument("--reports-dir", default=str(ROOT / "reports"))
    b.set_defaults(fn=cmd_build)

    pr = sub.add_parser("price")
    pr.add_argument("--cost", type=float, required=True, help="coût produit (CAD)")
    pr.add_argument("--shipping", type=float, default=0.0)
    pr.add_argument("--duties", type=float, default=0.0)
    pr.add_argument("--cac", type=float, default=None)
    pr.add_argument("--market", type=float, default=None, help="prix médian du marché (CAD)")
    pr.set_defaults(fn=cmd_price)

    ac = sub.add_parser("actuals")
    ac.add_argument("--orders", required=True)
    ac.add_argument("--ads", default=None)
    ac.add_argument("--month", default=None)
    ac.add_argument("--reports-dir", default=str(ROOT / "reports"))
    ac.set_defaults(fn=cmd_actuals)

    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
