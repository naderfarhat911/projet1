"""Orchestrateur : exécute tous les agents dans l'ordre, une fois par passage.

    python -m src.agents.orchestrator            # selon config/autonomy.yaml
    python -m src.agents.orchestrator --dry-run  # force la simulation

Mode live seulement si autonomy.mode == "live" ET SHOPIFY_STORE est défini.
"""
import argparse
import os
import sys

from ..config import ROOT, load_config
from . import catalog, finance, market_watch, pricing_agent, reporting
from .connectors import MemoryStore, ShopifyStore
from .context import Context, State

AGENTS = [market_watch, catalog, pricing_agent, finance, reporting]


def default_paths(root=ROOT) -> dict:
    return {
        "raw": root / "data" / "raw", "data": root / "data",
        "reports": root / "reports", "state": root / "data" / "state.json",
        "journal": root / "data" / "journal.jsonl",
    }


def run_once(cfg, paths, store=None, force_dry_run=False, now=None) -> Context:
    state = State(paths["state"])
    auto = cfg["autonomy"]
    live = auto["mode"] == "live" and not force_dry_run
    if store is None:
        if live and os.environ.get("SHOPIFY_STORE"):
            store = ShopifyStore()
        else:
            store = MemoryStore()
            live_requested, live = live, False
    else:
        live_requested = live
    ctx = Context(cfg, store, state, paths, live=live, now=now)
    if auto.get("kill_switch"):
        ctx.escalate("orchestrator", "kill_switch activé : aucun agent exécuté")
        return ctx
    if live_requested and not live:
        ctx.escalate("orchestrator", "mode live demandé mais SHOPIFY_STORE absent : simulation")
    for agent in AGENTS:
        try:
            agent.run(ctx)
        except Exception as e:  # un agent en échec n'arrête pas les autres
            ctx.escalate(agent.NAME, f"erreur inattendue : {e!r}")
    state.save()
    return ctx


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="src.agents.orchestrator")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    ctx = run_once(load_config(), default_paths(), force_dry_run=a.dry_run)
    print(f"Mode : {'live' if ctx.live else 'dry_run'} — {len(ctx.entries)} événements, "
          f"{len(ctx.escalations)} signalement(s)")
    for e in ctx.escalations:
        print(f"  ! {e['agent']} : {e['reason']}" + (f" ({e['target']})" if e.get("target") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
