import copy

import pytest

from src.config import load_config
from src.pipeline import costs_for_row
from src.pricing import gain_ratio, market_positioned_price, min_price

CFG = load_config()
ROW = {"unit_cost": 8.0, "shipping_cost": 4.0, "duties": 0.0}


def test_all_expenses_included():
    c = costs_for_row(ROW, CFG)
    k = CFG["costs"]
    fx = 1 + k["supplier_payment_fx_fee_rate"]
    assert c.product_cost == pytest.approx(8.0 * fx)
    assert c.intl_shipping == pytest.approx(4.0 * fx)
    # TPS non récupérable à l'import (non inscrit)
    assert c.duties_taxes_import == pytest.approx(12.0 * fx * CFG["business"]["import_tax_rate"])
    # taxes sur la pub non récupérables
    assert c.ads_cac == pytest.approx(k["ads_cac"] * (1 + k["ads_tax_rate"]))
    for f in ("brokerage", "lost_parcel_allowance", "customer_service", "packaging",
              "returns_allowance", "chargeback_allowance", "payment_fixed"):
        assert getattr(c, f) == pytest.approx(k[f])
    assert c.rate == pytest.approx(k["payment_rate"] + k["platform_rate"] + k["discount_rate"])


def test_gst_registered_lowers_costs():
    cfg = copy.deepcopy(CFG)
    cfg["business"]["gst_registered"] = True
    assert costs_for_row(ROW, cfg).fixed < costs_for_row(ROW, CFG).fixed


def test_market_price_never_below_floor_nor_dumped():
    # plancher bas : on vend près du marché (pas de guerre de prix)
    p = market_positioned_price(20.0, 50.0, 0.95, 1.10)
    assert p == pytest.approx(47.99)
    # plancher entre la cible et le plafond : on vend au plancher (arrondi)
    p = market_positioned_price(49.20, 50.0, 0.95, 1.10)
    assert 49.20 <= p <= 55.0
    # plancher > plafond : non viable
    assert market_positioned_price(56.0, 50.0, 0.95, 1.10) is None
    # arrondi qui dépasserait le plafond : on reste sous le plafond
    p = market_positioned_price(54.995, 50.0, 0.95, 1.10)
    assert p is not None and 54.995 <= p <= 55.0 + 1e-9


def test_listed_price_keeps_target():
    c = costs_for_row(ROW, CFG)
    floor = min_price(c, 0.33, "markup")
    p = market_positioned_price(floor, 60.0)
    assert gain_ratio(c, p, "markup") >= 0.33
