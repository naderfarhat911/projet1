"""Agent rapport : résumé périodique pour le propriétaire (lecture seule)."""
from datetime import datetime

NAME = "reporting"


def run(ctx) -> None:
    every = ctx.auto["reporting"]["every_days"]
    last = ctx.state.kv.get("last_report")
    if last and (ctx.now - datetime.fromisoformat(last)).days < every and not ctx.escalations:
        return
    prods = ctx.state.products
    lines = [f"# Rapport des agents — {ctx.now.date().isoformat()}", "",
             f"Mode : **{'LIVE' if ctx.live else 'SIMULATION (dry_run)'}**", "",
             "## Produits en boutique", ""]
    if prods:
        lines += ["| Produit | Statut | Prix | Plancher 33 % |", "|---|---|---|---|"]
        for h, p in sorted(prods.items()):
            lines.append(f"| {h} | {p['status']} | {p['price']:.2f} $ | {p['price_floor']:.2f} $ |")
    else:
        lines.append("Aucun produit en boutique pour l'instant.")
    lines += ["", "## Actions de ce passage", ""]
    acts = [e for e in ctx.entries if e.get("kind") not in ("info", "escalation")]
    lines += [f"- [{e['status']}] {e['agent']} : {e['kind']} {e.get('target', '')} {e.get('payload', '')}"
              for e in acts] or ["Aucune."]
    lines += ["", "## À votre attention (signalements)", ""]
    lines += [f"- {e['agent']} : {e['reason']}" + (f" ({e['target']})" if e.get("target") else "")
              for e in ctx.escalations] or ["Rien : tout est dans les garde-fous."]
    path = ctx.paths["reports"] / f"agents_{ctx.now.date().isoformat()}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ctx.state.kv["last_report"] = ctx.now.isoformat()
