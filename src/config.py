"""Chargement des fichiers de configuration YAML."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
NAMES = ("business", "platform", "filters", "costs", "autonomy")


def load_config(config_dir=None) -> dict:
    d = Path(config_dir) if config_dir else ROOT / "config"
    cfg = {}
    for name in NAMES:
        path = d / f"{name}.yaml"
        if not path.exists():
            raise FileNotFoundError(f"Configuration manquante : {path}")
        cfg[name] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return cfg
