"""État persistant, journal et exécution contrôlée des actions."""
import json
from datetime import datetime, timezone
from pathlib import Path


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class State:
    """État JSON versionné dans git (lisible, auditable)."""

    def __init__(self, path):
        self.path = Path(path)
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.data = {}
        self.data.setdefault("products", {})    # handle -> produit géré en boutique
        self.data.setdefault("evaluated", {})   # handle -> dernière évaluation
        self.data.setdefault("shortlist", [])   # handles retenus, par score
        self.data.setdefault("kv", {})

    @property
    def products(self) -> dict:
        return self.data["products"]

    @property
    def evaluated(self) -> dict:
        return self.data["evaluated"]

    @property
    def kv(self) -> dict:
        return self.data["kv"]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2, sort_keys=True, default=str),
            encoding="utf-8",
        )


class Context:
    def __init__(self, cfg, store, state: State, paths: dict, live: bool, now=None):
        self.cfg = cfg
        self.store = store
        self.state = state
        self.paths = {k: Path(v) for k, v in paths.items()}
        self.live = live
        self.now = now or utcnow()
        self.entries = []

    @property
    def auto(self) -> dict:
        return self.cfg["autonomy"]

    def _log(self, entry: dict) -> dict:
        entry = {"ts": self.now.isoformat(timespec="seconds"), **entry}
        self.entries.append(entry)
        j = self.paths["journal"]
        j.parent.mkdir(parents=True, exist_ok=True)
        with j.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        return entry

    def act(self, agent: str, kind: str, target: str, payload: dict, fn):
        """Exécute fn() en mode live ; sinon planifie seulement. Toujours journalisé."""
        if not self.live:
            self._log({"agent": agent, "kind": kind, "target": target,
                       "payload": payload, "status": "planned"})
            return None
        try:
            result = fn()
        except Exception as e:  # une action ratée ne bloque pas les autres agents
            self._log({"agent": agent, "kind": kind, "target": target,
                       "payload": payload, "status": "error", "error": str(e)})
            self.escalate(agent, f"échec de {kind} : {e}", target)
            return None
        self._log({"agent": agent, "kind": kind, "target": target,
                   "payload": payload, "status": "done"})
        return result

    def info(self, agent: str, message: str, **extra) -> None:
        self._log({"agent": agent, "kind": "info", "message": message, **extra})

    def escalate(self, agent: str, reason: str, target=None) -> None:
        """Situation hors garde-fous : rapportée au propriétaire, aucune action risquée."""
        self._log({"agent": agent, "kind": "escalation", "target": target, "reason": reason})

    @property
    def escalations(self) -> list:
        return [e for e in self.entries if e.get("kind") == "escalation"]
