"""Tests de bout en bout sur des données FICTIVES (jamais des données de marché)."""
import pandas as pd
import pytest

from src import actuals, ingest, pipeline, report, shopify
from src.config import load_config

CFG = load_config()


def row(**kw):
    base = dict(
        source="TEST", category="maison", rank=12, title="Produit test A",
        url="http://x", supplier="S", supplier_rating=4.8, orders=5000,
        supplier_age_years=4, currency="CAD", unit_cost=5.0, shipping_cost=3.0,
        duties=0.0, ship_days=8, weight_g=300, market_median_price=45.0,
        demand_score=0.7, competition_score=0.4, differentiation=0.5,
        fragile=False, regulated=False, brand_ip=False, seasonal_risk=False,
        image_url="",
    )
    base.update(kw)
    base.setdefault("handle", ingest.slugify(base["title"]))
    return base


def frame(*rows):
    return pd.DataFrame(rows)


def test_good_product_passes():
    short, rej, _ = pipeline.evaluate(frame(row()), CFG)
    assert len(short) == 1 and rej.empty
    r = short.iloc[0]
    assert r["gain_pessimistic"] >= 0.33 - 1e-9
    assert r["price_listed"] >= r["price_nominal"]
    assert 0 <= r["score"] <= 100


@pytest.mark.parametrize("override,fragment", [
    (dict(regulated=True), "réglementé"),
    (dict(brand_ip=True), "marque"),
    (dict(fragile=True), "fragile"),
    (dict(seasonal_risk=True), "saisonnier"),
    (dict(supplier_rating=4.2), "note fournisseur"),
    (dict(orders=200), "commandes"),
    (dict(ship_days=25), "livraison"),
    (dict(weight_g=3000), "poids"),
    (dict(market_median_price=20.0), "plafond marché"),
    (dict(market_median_price=float("nan")), "market_median_price"),
    (dict(supplier_age_years=float("nan")), "donnée manquante"),
])
def test_rejections(override, fragment):
    short, rej, _ = pipeline.evaluate(frame(row(**override)), CFG)
    assert short.empty and len(rej) == 1
    assert fragment in rej.iloc[0]["reasons"]


def test_shortlist_capped_and_sorted():
    rows = [row(title=f"Produit {i}", demand_score=i / 20) for i in range(15)]
    short, rej, _ = pipeline.evaluate(frame(*rows), CFG)
    assert len(short) == CFG["filters"]["max_shortlist"]
    assert list(short["score"]) == sorted(short["score"], reverse=True)
    assert len(rej) == 5


def test_ingest_rank_fx_dedupe(tmp_path):
    raw = pd.DataFrame([
        row(rank=3, title="Top 3"), row(rank=11, title="Gadget Bleu"),
        row(rank=20, title="Gadget bleu", orders=100),  # doublon
        row(rank=21, title="Hors plage"),
        row(rank=15, title="Produit USD", currency="USD", unit_cost=10.0),
    ])
    raw.to_csv(tmp_path / "export.csv", index=False)
    cand = ingest.build_candidates(tmp_path, CFG["business"], CFG["filters"])
    assert sorted(cand["title"]) == ["Gadget Bleu", "Produit USD"]
    assert cand["rank"].between(11, 20).all()
    usd = cand[cand["title"] == "Produit USD"].iloc[0]
    expected = 10.0 * 1.37 * 1.03
    assert usd["unit_cost"] == pytest.approx(expected)
    assert (cand["currency"] == "CAD").all()


def test_ingest_missing_columns_and_empty_dir(tmp_path):
    with pytest.raises(FileNotFoundError):
        ingest.load_raw(tmp_path)
    with pytest.raises(ValueError):
        ingest.normalize(pd.DataFrame({"title": ["x"]}), CFG["business"])


def test_report_and_shopify(tmp_path):
    short, rej, _ = pipeline.evaluate(frame(row(), row(title="Rejeté", regulated=True)), CFG)
    report.write_launch_batch(tmp_path / "b.md", short, rej, CFG)
    text = (tmp_path / "b.md").read_text(encoding="utf-8")
    assert "Produit test A" in text and "ASSUMPTION" in text and "Rejeté" in text
    sh = shopify.to_shopify(short)
    assert list(sh.columns) == shopify.COLUMNS
    assert sh.iloc[0]["Status"] == "draft" and sh.iloc[0]["Published"] == "FALSE"
    assert float(sh.iloc[0]["Variant Price"]) == short.iloc[0]["price_listed"]


def test_actuals():
    orders = pd.DataFrame([
        dict(order_id="1", date="2026-12-01", handle="a", price_paid=40, product_cost=8,
             shipping_cost=4, duties=0, packaging=0.5, payment_fees=1.5, refund_amount=0),
        dict(order_id="2", date="2026-12-02", handle="a", price_paid=40, product_cost=8,
             shipping_cost=4, duties=0, packaging=0.5, payment_fees=1.5, refund_amount=40),
        dict(order_id="3", date="2026-11-30", handle="b", price_paid=40, product_cost=8,
             shipping_cost=4, duties=0, packaging=0.5, payment_fees=1.5, refund_amount=0),
    ])
    ads = pd.DataFrame([dict(date="2026-12-01", handle="a", spend=5.0)])
    res = actuals.compute(orders, ads, CFG, month="2026-12")
    assert list(res["handle"]) == ["a"]
    a = res.iloc[0]
    assert a["orders"] == 2 and a["net_revenue"] == pytest.approx(40)
    # revenu net 40 - (coûts 28 + pub 5 + frais fixes 1,6) = 5,40 $ => 15,6 % < 33 %
    assert a["gain"] == pytest.approx(5.4)
    assert a["gain_ratio"] == pytest.approx(5.4 / 34.6, abs=1e-3)
    assert a["status"] == "SOUS LA CIBLE"
