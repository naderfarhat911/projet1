"""Scénario pessimiste (SPEC §4.4) : coût produit +10 %, CAC +25 %, retours x2."""
from dataclasses import replace

from .pricing import Costs


def pessimistic(
    costs: Costs,
    product_cost_mult: float = 1.10,
    ads_cac_mult: float = 1.25,
    returns_mult: float = 2.0,
) -> Costs:
    return replace(
        costs,
        product_cost=costs.product_cost * product_cost_mult,
        ads_cac=costs.ads_cac * ads_cac_mult,
        returns_allowance=costs.returns_allowance * returns_mult,
    )


def from_config(costs: Costs, cost_cfg: dict) -> Costs:
    p = cost_cfg.get("pessimistic", {})
    return pessimistic(
        costs,
        p.get("product_cost_mult", 1.10),
        p.get("ads_cac_mult", 1.25),
        p.get("returns_mult", 2.0),
    )
