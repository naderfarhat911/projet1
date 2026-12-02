"""Agents autonomes : tests avec la boutique en mémoire et des données FICTIVES."""
import copy
import json
import os
import time
from datetime import datetime, timezone

import pandas as pd
import pytest

from src.agents import orchestrator
from src.agents.connectors import MemoryStore
from src.agents.pricing_agent import next_price
from src.config import load_config
from tests.test_pipeline import row

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)


def cfg(mode="live", **auto):
    c = copy.deepcopy(load_config())
    c["autonomy"]["mode"] = mode
    for k, v in auto.items():
        c["autonomy"][k] = v
    return c


def setup(tmp_path, rows):
    paths = {k: tmp_path / v for k, v in {
        "raw": "raw", "data": "data", "reports": "reports",
        "state": "data/state.json", "journal": "data/journal.jsonl"}.items()}
    paths["raw"].mkdir()
    write_raw(paths, rows)
    return paths


def write_raw(paths, rows, name="export.csv"):
    df = pd.DataFrame(rows).drop(columns="handle")
    f = paths["raw"] / name
    df.to_csv(f, index=False)
    t = time.time() + len(list(paths["raw"].iterdir()))
    os.utime(f, (t, t))


def products(n, **kw):
    return [row(title=f"Produit {i}", demand_score=i / 10, description_fr="Desc FR vérifiée",
                description_en="Verified EN desc", **kw) for i in range(n)]


def test_full_cycle_publishes_within_caps(tmp_path):
    paths = setup(tmp_path, products(5))
    store = MemoryStore()
    ctx = orchestrator.run_once(cfg(), paths, store=store, now=NOW)
    assert len(store.products) == 3  # max_new_products_per_run
    assert all(p["status"] == "ACTIVE" for p in store.products.values())
    state = json.loads(paths["state"].read_text())
    assert len(state["products"]) == 3
    for p in store.products.values():
        assert p["price"] >= state["evaluated"][p["handle"]]["price_floor"]
    assert (paths["reports"] / "agents_2026-12-02.md").exists()
    # second passage : les 2 restants
    orchestrator.run_once(cfg(), paths, store=store, now=NOW)
    assert len(store.products) == 5
    assert not ctx.escalations


def test_dry_run_changes_nothing(tmp_path):
    paths = setup(tmp_path, products(2))
    store = MemoryStore()
    ctx = orchestrator.run_once(cfg(mode="dry_run"), paths, store=store, now=NOW)
    assert store.products == {}
    assert any(e.get("status") == "planned" for e in ctx.entries)


def test_kill_switch(tmp_path):
    paths = setup(tmp_path, products(2))
    store = MemoryStore()
    ctx = orchestrator.run_once(cfg(kill_switch=True), paths, store=store, now=NOW)
    assert store.products == {} and ctx.escalations


def test_missing_description_goes_draft_and_escalates(tmp_path):
    paths = setup(tmp_path, [row(title="Sans description")])
    store = MemoryStore()
    ctx = orchestrator.run_once(cfg(), paths, store=store, now=NOW)
    assert [p["status"] for p in store.products.values()] == ["DRAFT"]
    assert any("description" in e["reason"] for e in ctx.escalations)


def test_market_change_reprices_and_pauses(tmp_path):
    paths = setup(tmp_path, products(2))
    store = MemoryStore()
    orchestrator.run_once(cfg(), paths, store=store, now=NOW)
    before = {p["handle"]: p["price"] for p in store.products.values()}
    # Nouveau relevé : le marché du produit 0 baisse sous le plancher, celui du 1 monte.
    rows = products(2)
    rows[0]["market_median_price"] = 20.0
    rows[1]["market_median_price"] = 70.0
    write_raw(paths, rows, "export2.csv")
    (paths["raw"] / "export.csv").unlink()
    ctx = orchestrator.run_once(cfg(), paths, store=store, now=NOW)
    after = {p["handle"]: p for p in store.products.values()}
    assert after["produit-0"]["status"] == "DRAFT"
    assert after["produit-1"]["price"] > before["produit-1"]
    assert after["produit-1"]["price"] <= before["produit-1"] * 1.15 + 1
    assert any(e["target"] == "produit-0" for e in ctx.escalations)


def test_finance_stop_rule(tmp_path):
    paths = setup(tmp_path, products(1))
    store = MemoryStore()
    orchestrator.run_once(cfg(), paths, store=store, now=NOW)
    pid, prod = next(iter(store.products.items()))
    # 30 commandes vendues à moitié prix (ex. rabais excessifs) -> sous la cible
    store.orders = [{"order_id": str(i), "date": "2026-11-20", "handle": prod["handle"],
                     "quantity": 1, "revenue": prod["price"] / 2, "refund": 0.0} for i in range(30)]
    ctx = orchestrator.run_once(cfg(), paths, store=store, now=NOW)
    assert store.products[pid]["status"] == "DRAFT"
    assert any("règle d'arrêt" in e["reason"] for e in ctx.escalations)
    assert (paths["reports"] / "actuals_auto.md").exists()


def test_finance_healthy_product_stays(tmp_path):
    paths = setup(tmp_path, products(1))
    store = MemoryStore()
    orchestrator.run_once(cfg(), paths, store=store, now=NOW)
    pid, prod = next(iter(store.products.items()))
    store.orders = [{"order_id": str(i), "date": "2026-11-20", "handle": prod["handle"],
                     "quantity": 1, "revenue": prod["price"], "refund": 0.0} for i in range(40)]
    orchestrator.run_once(cfg(), paths, store=store, now=NOW)
    assert store.products[pid]["status"] == "ACTIVE"


def test_next_price_rules():
    assert next_price(40.0, 50.0, 30.0, 0.15) == pytest.approx(46.99)   # pas limité, arrondi
    assert next_price(40.0, 41.0, 30.0, 0.15) == 41.0                   # cible atteignable
    assert next_price(40.0, 20.0, 38.0, 0.15) >= 38.0                    # plancher l'emporte


def test_no_data_escalates(tmp_path):
    paths = setup(tmp_path, products(1))
    (paths["raw"] / "export.csv").unlink()
    ctx = orchestrator.run_once(cfg(), paths, store=MemoryStore(), now=NOW)
    assert any("aucune donnée" in e["reason"] for e in ctx.escalations)
