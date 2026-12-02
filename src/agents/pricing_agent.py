"""Agent prix : garde chaque produit actif aligné sur le marché, jamais sous le
plancher de 33 %, et met en pause un produit devenu non rentable."""
from ..pricing import round_price

NAME = "pricing"


def next_price(current: float, target: float, floor: float, max_step: float) -> float:
    """Rapproche le prix de la cible par pas limités ; le plancher l'emporte toujours."""
    lo, hi = current * (1 - max_step), current * (1 + max_step)
    p = min(max(target, lo), hi)
    if p < floor:
        p = floor
    return round_price(p) if abs(p - target) > 0.005 else target


def run(ctx) -> None:
    step = ctx.auto["pricing"]["max_price_change_pct_per_run"]
    for handle, prod in ctx.state.products.items():
        if prod["status"] != "ACTIVE":
            continue
        ev = ctx.state.evaluated.get(handle)
        if ev is None:
            continue  # aucune donnée récente : on ne touche à rien
        if not ev["passed"]:
            ok = ctx.act(NAME, "pause_product", handle, {"reason": ev["reasons"]},
                         lambda p=prod: ctx.store.set_status(p["id"], "DRAFT") or True)
            if ok:
                prod["status"] = "DRAFT"
                prod["paused_reason"] = ev["reasons"]
            ctx.escalate(NAME, f"produit mis en pause : {ev['reasons']}", handle)
            continue
        target, floor = ev["price_listed"], ev["price_floor"]
        new = next_price(prod["price"], target, floor, step)
        if abs(new - prod["price"]) < 0.005:
            continue
        ok = ctx.act(NAME, "update_price", handle,
                     {"from": prod["price"], "to": new, "target": target, "floor": floor},
                     lambda p=prod, n=new: ctx.store.update_price(p["id"], n) or True)
        if ok:
            prod.update(price=new, price_floor=floor, unit_costs=ev["unit_costs"])
