"""Export CSV d'import produits Shopify (SPEC Phase 5).

Les produits sont créés en statut `draft` : rien n'est publié automatiquement.
"""
import html

import pandas as pd

from .report import description_en, description_fr

COLUMNS = [
    "Handle", "Title", "Body (HTML)", "Vendor", "Type", "Tags", "Published",
    "Option1 Name", "Option1 Value", "Variant SKU", "Variant Grams",
    "Variant Inventory Tracker", "Variant Inventory Policy",
    "Variant Fulfillment Service", "Variant Price", "Variant Requires Shipping",
    "Variant Taxable", "Image Src", "Status",
]


def to_shopify(short: pd.DataFrame, vendor: str = "") -> pd.DataFrame:
    rows = []
    for _, r in short.iterrows():
        body = (
            f"<p>{html.escape(description_fr(r['title']))}</p>"
            f"<p lang=\"en\">{html.escape(description_en(r['title']))}</p>"
        )
        rows.append({
            "Handle": r["handle"],
            "Title": r["title"],
            "Body (HTML)": body,
            "Vendor": vendor,
            "Type": r["category"],
            "Tags": r["category"],
            "Published": "FALSE",
            "Option1 Name": "Title",
            "Option1 Value": "Default Title",
            "Variant SKU": r["handle"].upper()[:30],
            "Variant Grams": int(r["weight_g"]),
            "Variant Inventory Tracker": "",
            "Variant Inventory Policy": "continue",
            "Variant Fulfillment Service": "manual",
            "Variant Price": f"{r['price_listed']:.2f}",
            "Variant Requires Shipping": "TRUE",
            "Variant Taxable": "TRUE",
            "Image Src": r["image_url"] or "",
            "Status": "draft",
        })
    return pd.DataFrame(rows, columns=COLUMNS)
