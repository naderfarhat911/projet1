"""Score de priorisation 0-100 (SPEC §5.4)."""
import pandas as pd


def _clip(x: float) -> float:
    return 0.0 if pd.isna(x) else max(0.0, min(1.0, float(x)))


def score(row, weights: dict, max_ship_days: float, market_ceiling: float) -> float:
    # Robustesse : écart entre le plancher de rentabilité (33 % pessimiste) et
    # le plafond du marché, saturé à 25 %. Plus l'écart est grand, plus le
    # produit résiste à une hausse des coûts ou une baisse des prix du marché.
    headroom = (market_ceiling - row["price_floor"]) / market_ceiling
    parts = {
        "margin": _clip(headroom / 0.25),
        "demand": _clip(row["demand_score"]),
        "competition": 1.0 - _clip(row["competition_score"]) if not pd.isna(row["competition_score"]) else 0.0,
        "supplier": _clip((row["supplier_rating"] - 4.0) / 1.0),
        "delay": _clip(1.0 - row["ship_days"] / max_ship_days),
        "differentiation": _clip(row["differentiation"]),
    }
    total_w = sum(weights.values())
    return round(100 * sum(weights[k] * parts[k] for k in parts) / total_w, 1)
