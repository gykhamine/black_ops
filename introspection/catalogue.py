"""Catalogue d'actions (section 4, 8 étape 1, 14)."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ACTIONS_JSONL = Path(__file__).resolve().parent.parent / "catalogue" / "actions.jsonl"


def charger_actions(chemin: Path = ACTIONS_JSONL) -> list[dict]:
    if not chemin.exists():
        return []
    return [json.loads(l) for l in chemin.read_text(encoding="utf-8").splitlines() if l.strip()]


def empreinte_env(actions: list[dict]) -> str:
    """Empreinte triée des actions (base de l'env_hash, J2)."""
    lignes = sorted(json.dumps(a, sort_keys=True, ensure_ascii=False) for a in actions)
    return hashlib.sha256("\n".join(lignes).encode()).hexdigest()


def extraire_actions_python(module: str, domaine: str = "environnement") -> list[dict]:
    """Extrait fonctions et classes par AST (section 14)."""
    import importlib, inspect
    actions = []
    try:
        mod = importlib.import_module(module)
    except ImportError:
        return actions
    for nom, obj in inspect.getmembers(mod):
        if nom.startswith("_"):
            continue
        if inspect.isfunction(obj) or inspect.isclass(obj):
            actions.append({
                "id": f"py:{module}.{nom}",
                "type": "python",
                "domaine": domaine,
                "source": module,
                "params": list(inspect.signature(obj).parameters) if callable(obj) else [],
                "recoit": [],
                "rend": None,
                "effets": ["lit"],
            })
    return actions
