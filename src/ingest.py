"""Lecture des exports de classements (CSV) -> data/candidates.csv (SPEC §5.1-5.2).

Aucune donnée n'est inventée : une valeur absente reste vide (NaN) et sera
signalée par les filtres comme « donnée manquante ».
"""
import re
from pathlib import Path

import pandas as pd

REQUIRED = [
    "source", "category", "rank", "title", "url",
    "supplier_rating", "orders", "unit_cost", "shipping_cost",
    "ship_days", "weight_g",
]
OPTIONAL_DEFAULTS = {
    "supplier": "", "supplier_age_years": float("nan"), "currency": "CAD",
    "duties": 0.0, "market_median_price": float("nan"),
    "demand_score": float("nan"), "competition_score": float("nan"),
    "differentiation": float("nan"), "image_url": "",
    "description_fr": "", "description_en": "",
    "fragile": False, "regulated": False, "brand_ip": False,
    "seasonal_risk": False,
}
NUMERIC = [
    "rank", "supplier_rating", "orders", "unit_cost", "shipping_cost",
    "ship_days", "weight_g", "supplier_age_years", "duties",
    "market_median_price", "demand_score", "competition_score",
    "differentiation",
]
BOOLS = ["fragile", "regulated", "brand_ip", "seasonal_risk"]


def to_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    if pd.isna(v):
        return False
    return str(v).strip().lower() in {"1", "true", "yes", "oui", "vrai", "y", "x"}


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return s[:60] or "produit"


def load_raw(raw_dir) -> pd.DataFrame:
    files = sorted(
        p for p in Path(raw_dir).glob("*.csv")
        if not p.name.startswith("_") and "template" not in p.name.lower()
    )
    if not files:
        raise FileNotFoundError(
            f"Aucun export CSV dans {raw_dir}. Copiez "
            "data/templates/candidates_template.csv, remplissez-le avec les "
            "classements réels et placez-le dans ce dossier."
        )
    frames = []
    for p in files:
        df = pd.read_csv(p, dtype=str, keep_default_na=False, na_values=[""])
        df["_file"] = p.name
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def normalize(df: pd.DataFrame, business: dict) -> pd.DataFrame:
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Colonnes obligatoires manquantes : {missing}")
    df = df.copy()
    for col, default in OPTIONAL_DEFAULTS.items():
        if col not in df.columns:
            df[col] = default
    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in BOOLS:
        df[col] = df[col].map(to_bool)
    df["currency"] = df["currency"].fillna("CAD").astype(str).str.upper()
    df["duties"] = df["duties"].fillna(0.0)

    fx = business["fx_to_cad"]
    margin = business.get("fx_safety_margin", 0.0)
    unknown = set(df["currency"]) - set(fx)
    if unknown:
        raise ValueError(f"Devise(s) sans taux dans business.yaml : {sorted(unknown)}")
    rate = df["currency"].map(
        lambda c: fx[c] if c == "CAD" else fx[c] * (1 + margin)
    )
    for col in ("unit_cost", "shipping_cost", "duties"):
        df[col] = df[col] * rate
    df["currency"] = "CAD"
    return df


def select_rank(df: pd.DataFrame, rank_min: int, rank_max: int) -> pd.DataFrame:
    return df[(df["rank"] >= rank_min) & (df["rank"] <= rank_max)].copy()


def dedupe(df: pd.DataFrame) -> pd.DataFrame:
    """Un même produit listé par plusieurs sources : on garde la plus grosse
    source de commandes."""
    key = df["title"].astype(str).str.lower().map(
        lambda t: " ".join(sorted(set(re.findall(r"[a-z0-9àâçéèêëîïôûù]+", t))))
    )
    df = df.assign(_key=key).sort_values("orders", ascending=False)
    df = df.drop_duplicates("_key").drop(columns="_key")
    df["handle"] = df["title"].map(slugify)
    # handles uniques
    dup = df["handle"].duplicated(keep=False)
    df.loc[dup, "handle"] = df.loc[dup, "handle"] + "-" + df.loc[dup].groupby("handle").cumcount().astype(str)
    return df.sort_values(["category", "rank"]).reset_index(drop=True)


def build_candidates(raw_dir, business: dict, filters_cfg: dict) -> pd.DataFrame:
    df = normalize(load_raw(raw_dir), business)
    df = select_rank(df, filters_cfg["rank_min"], filters_cfg["rank_max"])
    return dedupe(df)
