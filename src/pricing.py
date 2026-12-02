"""Moteur de prix et de marge (SPEC §4). Fonctions pures, toutes valeurs en CAD.

Soit F les coûts fixes par commande et r les frais proportionnels au prix P :
    coût total C = F + r*P ; gain = P - C

mode "markup" : gain = g*C     ->  P = (1+g)*F / (1 - (1+g)*r)
mode "margin" : gain = g*P     ->  P = F / (1 - r - g)
"""
import math
from dataclasses import dataclass

MODES = ("markup", "margin")
EPS = 1e-9


@dataclass(frozen=True)
class Costs:
    product_cost: float
    intl_shipping: float = 0.0
    duties_taxes_import: float = 0.0
    packaging: float = 0.0
    ads_cac: float = 0.0
    returns_allowance: float = 0.0
    chargeback_allowance: float = 0.0
    payment_fixed: float = 0.0
    overhead_per_order: float = 0.0
    payment_rate: float = 0.0
    platform_rate: float = 0.0

    @property
    def fixed(self) -> float:
        """F : coûts par commande indépendants du prix."""
        return (
            self.product_cost + self.intl_shipping + self.duties_taxes_import
            + self.packaging + self.ads_cac + self.returns_allowance
            + self.chargeback_allowance + self.payment_fixed
            + self.overhead_per_order
        )

    @property
    def rate(self) -> float:
        """r : frais proportionnels au prix de vente."""
        return self.payment_rate + self.platform_rate


def _check_mode(mode: str) -> None:
    if mode not in MODES:
        raise ValueError(f"mode inconnu : {mode!r} (attendu : {MODES})")


def min_price(costs: Costs, g: float = 0.33, mode: str = "markup") -> float:
    """Prix de vente minimal (hors taxes de vente) pour atteindre le gain g."""
    _check_mode(mode)
    f, r = costs.fixed, costs.rate
    if mode == "markup":
        num, denom = (1 + g) * f, 1 - (1 + g) * r
    else:
        num, denom = f, 1 - r - g
    if denom <= 0:
        raise ValueError(
            f"Formule invalide (dénominateur {denom:.4f} <= 0) : frais "
            f"proportionnels r={r:.3f} trop élevés pour atteindre g={g:.2f}"
        )
    return num / denom


def round_price(p: float) -> float:
    """Arrondi vers le haut au prochain prix en .99 (jamais vers le bas)."""
    c = math.floor(p) + 0.99
    if c < p - EPS:
        c += 1
    return round(c, 2)


def total_cost(costs: Costs, price: float) -> float:
    return costs.fixed + costs.rate * price


def net_gain(costs: Costs, price: float) -> float:
    return price - total_cost(costs, price)


def gain_ratio(costs: Costs, price: float, mode: str = "markup") -> float:
    """Gain relatif : gain/coût total (markup) ou gain/prix (margin)."""
    _check_mode(mode)
    gain = net_gain(costs, price)
    base = total_cost(costs, price) if mode == "markup" else price
    return gain / base


def listed_price(costs: Costs, g: float = 0.33, mode: str = "markup") -> float:
    """Prix affiché : minimum arrondi à .99, avec vérification du gain."""
    p = round_price(min_price(costs, g, mode))
    if gain_ratio(costs, p, mode) < g - EPS:  # ne devrait jamais arriver
        raise AssertionError("le prix arrondi n'atteint pas la cible")
    return p
