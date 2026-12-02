"""Agent veille marché : dès qu'une nouvelle donnée entre dans data/raw/,
il réévalue tous les produits (coûts, plancher 33 %, prix marché, score)."""
from pathlib import Path

import pandas as pd

from ..pipeline import build_all

NAME = "market_watch"
KEEP = ["handle", "title", "category", "passed", "reasons", "price_floor",
        "price_listed", "market_median_price", "score", "weight_g", "image_url",
        "description_fr", "description_en", "unit_costs"]


def _clean(v):
    """Valeur JSON propre (NaN -> None, types numpy -> types Python)."""
    if isinstance(v, float) and pd.isna(v):
        return None
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    return v.item() if hasattr(v, "item") else v


def run(ctx) -> None:
    raw = ctx.paths["raw"]
    files = [p for p in Path(raw).glob("*.csv")
             if not p.name.startswith("_") and "template" not in p.name.lower()]
    if not files:
        ctx.escalate(NAME, "aucune donnée de marché dans data/raw/ : l'agent de recherche "
                           "doit produire un export avant tout lancement")
        return
    latest = max(p.stat().st_mtime for p in files)
    if latest <= ctx.state.kv.get("last_ingest_mtime", 0):
        ctx.info(NAME, "aucune nouvelle donnée de marché")
        return
    _, short, _, all_df = build_all(raw, ctx.paths["data"], ctx.paths["reports"], ctx.cfg)
    ctx.state.data["evaluated"] = {
        r["handle"]: {k: _clean(r.get(k)) for k in KEEP} for _, r in all_df.iterrows()
    }
    ctx.state.data["shortlist"] = list(short["handle"]) if not short.empty else []
    ctx.state.kv["last_ingest_mtime"] = latest
    ctx.info(NAME, f"{len(all_df)} produits réévalués, {len(short)} retenus",
             shortlist=ctx.state.data["shortlist"])
