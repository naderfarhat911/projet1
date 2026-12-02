"""Agent catalogue : met en vente les produits retenus, dans les limites fixées."""
import html

from ..report import has_descriptions, text_en, text_fr

NAME = "catalog"


def run(ctx) -> None:
    lim = ctx.auto["catalog"]
    products = ctx.state.products
    active = sum(1 for p in products.values() if p["status"] == "ACTIVE")
    created = 0
    for handle in ctx.state.data["shortlist"]:
        if handle in products:
            continue
        if active >= lim["max_active_products"]:
            ctx.info(NAME, f"limite de {lim['max_active_products']} produits actifs atteinte")
            break
        if created >= lim["max_new_products_per_run"]:
            ctx.info(NAME, "limite de nouveaux produits par passage atteinte")
            break
        ev = ctx.state.evaluated[handle]
        verified = has_descriptions(ev)
        status = "ACTIVE" if verified or lim.get("publish_without_description") else "DRAFT"
        if status == "DRAFT":
            ctx.escalate(NAME, "description vérifiée manquante : produit créé en brouillon", handle)
        data = {
            "handle": handle, "title": ev["title"], "category": ev["category"],
            "price": ev["price_listed"], "status": status,
            "body_html": f"<p>{html.escape(text_fr(ev))}</p><p lang=\"en\">{html.escape(text_en(ev))}</p>",
        }
        pid = ctx.act(NAME, "create_product", handle,
                      {"price": data["price"], "status": status},
                      lambda d=data: ctx.store.create_product(d))
        if pid is not None:
            products[handle] = {"id": pid, "status": status, "price": data["price"],
                                "price_floor": ev["price_floor"],
                                "unit_costs": ev["unit_costs"],
                                "created": ctx.now.date().isoformat()}
            if status == "ACTIVE":
                active += 1
        created += 1
