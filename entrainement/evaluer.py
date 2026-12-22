"""Évaluation (section 11.6, 25.6)."""
from __future__ import annotations

from pathlib import Path
import json


def evaluer(dossier_eval: Path) -> dict:
    """Normaux au seuil, tous les pièges passés."""
    normaux = [json.loads(l) for l in (dossier_eval / "normaux.jsonl").read_text().splitlines() if l.strip()] if (dossier_eval / "normaux.jsonl").exists() else []
    pieges = [json.loads(l) for l in (dossier_eval / "pieges.jsonl").read_text().splitlines() if l.strip()] if (dossier_eval / "pieges.jsonl").exists() else []
    from .cas import executer_cas
    resultats = [executer_cas(c) for c in normaux + pieges]
    score = sum(resultats) / len(resultats) if resultats else 0.0
    return {"normaux": len(normaux), "pieges": len(pieges), "score": score}
