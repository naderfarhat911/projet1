"""Rapport de décision reports/launch_batch.md (SPEC Phase 4)."""
from datetime import date

import pandas as pd

from .pricing import net_gain, total_cost
from .pipeline import costs_for_row


def description_fr(title: str) -> str:
    return (
        f"{title}. [À RÉVISER : décrire les caractéristiques réelles vérifiées "
        "sur l'échantillon (matériaux, dimensions, contenu de la boîte). "
        "Ne pas inventer de caractéristiques.]"
    )


def description_en(title: str) -> str:
    return (
        f"{title}. [TO REVIEW: describe verified features from the sample "
        "(materials, dimensions, box contents). Do not invent features.]"
    )


def _pct(x) -> str:
    return "—" if pd.isna(x) else f"{x * 100:.1f} %"


def write_launch_batch(path, short, rejected, cfg: dict) -> None:
    b = cfg["business"]
    mode = b["target_mode"]
    lines = [
        "# Lot de lancement",
        "",
        f"Généré le {date.today().isoformat()} — cible : **{b['target_gain']*100:.0f} %** "
        f"(mode `{mode}` : "
        + ("gain / coût total" if mode == "markup" else "gain / prix de vente") + ").",
        "",
        "> Les coûts de publicité, retours, frais fixes et taux de change viennent de "
        "`config/*.yaml` et sont des **ASSUMPTION** tant qu'ils ne sont pas remplacés par "
        "des données réelles. Les prix de marché proviennent des exports saisis dans "
        "`data/raw/`. Rien n'a été vérifié auprès des fournisseurs : commander un "
        "échantillon avant tout lancement.",
        "",
    ]
    if short.empty:
        lines += ["**Aucun produit n'a passé les filtres et la porte de viabilité.**", ""]
    else:
        lines += [
            "## Synthèse", "",
            "| # | Produit | Catégorie | Prix listé | Gain nominal | Gain pessimiste | Score |",
            "|---|---|---|---|---|---|---|",
        ]
        for i, r in short.iterrows():
            lines.append(
                f"| {i+1} | {r['title']} | {r['category']} | {r['price_listed']:.2f} $ | "
                f"{_pct(r['gain_nominal'])} | {_pct(r['gain_pessimistic'])} | {r['score']} |"
            )
        lines.append("")
        for i, r in short.iterrows():
            costs = costs_for_row(r, cfg)
            p = r["price_listed"]
            lines += [
                f"## {i+1}. {r['title']}", "",
                f"- Source / rang : {r['source']} / {int(r['rank'])} — fournisseur : "
                f"{r['supplier'] or 'n/d'} (note {r['supplier_rating']}, {int(r['orders'])} commandes)",
                f"- Lien : {r['url']}",
                f"- Coût produit : {costs.product_cost:.2f} $ ; expédition : {costs.intl_shipping:.2f} $ ; "
                f"douane : {costs.duties_taxes_import:.2f} $",
                f"- Coût total de la commande au prix listé : {total_cost(costs, p):.2f} $ ; "
                f"gain net nominal : {net_gain(costs, p):.2f} $",
                f"- Prix minimal nominal : {r['price_nominal']:.2f} $ ; prix listé (protégé "
                f"scénario pessimiste) : **{p:.2f} $** ; médiane marché : {r['market_median_price']:.2f} $",
                "- Risques à vérifier : code SH et droits de douane réels, certification / "
                "étiquetage bilingue si applicable, qualité de l'échantillon, fournisseur de secours.",
                f"- Fiche FR : {description_fr(r['title'])}",
                f"- Fiche EN : {description_en(r['title'])}",
                "",
            ]
    lines += ["## Produits rejetés (résumé)", ""]
    if rejected.empty:
        lines.append("Aucun.")
    else:
        lines += ["| Produit | Raison(s) |", "|---|---|"]
        for _, r in rejected.iterrows():
            lines.append(f"| {r['title']} | {r['reasons']} |")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
