"""Toile de modèles hachée (section 22.4)."""
from __future__ import annotations

import hashlib
import json


def hacher(octets: bytes) -> str:
    return hashlib.sha256(octets).hexdigest()


def bloc(version: dict, poids: bytes, parent: str | None, dataset: str, env_hash: str, score: float) -> dict:
    """Empreinte d'un bloc : tout ce qui définit la version, plus le hachage du parent."""
    corps = {
        "competence": version["competence"],
        "numero": version["numero"],
        "poids": hacher(poids),
        "parent": parent,
        "dataset": dataset,
        "env_hash": env_hash,
        "score_eval": round(score, 6),
    }
    corps["hash"] = hacher(json.dumps(corps, sort_keys=True).encode())
    return corps
