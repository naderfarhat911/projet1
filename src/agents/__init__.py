"""Agents autonomes (SPEC §14).

Chaque agent est une fonction `run(ctx)` qui lit l'état, décide, et passe par
`ctx.act(...)` pour toute action sur la boutique. `ctx.act` applique le mode
(dry_run / live), journalise tout et respecte le kill switch.
"""
