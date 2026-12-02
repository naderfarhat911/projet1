import random

import pytest

from src.pricing import (Costs, gain_ratio, listed_price, min_price,
                         net_gain, round_price, total_cost)
from src.scenarios import pessimistic


def spec_costs():
    # Exemple SPEC §4.3 : F = 24,30 $ ; r = 2,9 %
    return Costs(product_cost=8.0, intl_shipping=4.0, packaging=0.5, ads_cac=10.0,
                 returns_allowance=1.5, payment_fixed=0.30, payment_rate=0.029)


def test_spec_example_markup():
    c = spec_costs()
    assert c.fixed == pytest.approx(24.30)
    p = min_price(c, 0.33, "markup")
    assert p == pytest.approx(33.62, abs=0.01)
    assert total_cost(c, p) == pytest.approx(25.28, abs=0.01)
    assert net_gain(c, p) / total_cost(c, p) == pytest.approx(0.33)
    assert gain_ratio(c, p, "margin") == pytest.approx(0.248, abs=0.001)


def test_margin_mode():
    c = spec_costs()
    p = min_price(c, 0.33, "margin")
    assert p == pytest.approx(24.30 / (1 - 0.029 - 0.33))
    assert gain_ratio(c, p, "margin") == pytest.approx(0.33)


def test_round_price_never_down():
    for p in (33.62, 33.99, 33.995, 34.0, 10.0, 0.5):
        r = round_price(p)
        assert r >= p - 1e-9
        assert round(r % 1, 2) == 0.99


def test_listed_price_property():
    rng = random.Random(42)
    for _ in range(500):
        c = Costs(product_cost=rng.uniform(1, 40), intl_shipping=rng.uniform(0, 15),
                  ads_cac=rng.uniform(0, 25), returns_allowance=rng.uniform(0, 5),
                  payment_fixed=0.3, payment_rate=rng.uniform(0, 0.1))
        for mode in ("markup", "margin"):
            p = listed_price(c, 0.33, mode)
            assert gain_ratio(c, p, mode) >= 0.33 - 1e-9


def test_invalid_formula_raises():
    with pytest.raises(ValueError):
        min_price(Costs(product_cost=5, payment_rate=0.8), 0.33, "markup")
    with pytest.raises(ValueError):
        min_price(Costs(product_cost=5, payment_rate=0.7), 0.33, "margin")
    with pytest.raises(ValueError):
        min_price(Costs(product_cost=5), 0.33, "autre")


def test_pessimistic_price_protects_target():
    c = spec_costs()
    pess = pessimistic(c)
    assert pess.product_cost == pytest.approx(8.8)
    assert pess.ads_cac == pytest.approx(12.5)
    assert pess.returns_allowance == pytest.approx(3.0)
    p = listed_price(pess, 0.33, "markup")
    assert gain_ratio(pess, p, "markup") >= 0.33 - 1e-9
    assert gain_ratio(c, p, "markup") > 0.33
    assert p > listed_price(c, 0.33, "markup")
