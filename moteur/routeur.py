"""Routage par clé et compétence (section 11.5, 14)."""
from __future__ import annotations

from pathlib import Path
import json


def charger_cles(chemin: Path) -> dict:
    if not chemin.exists():
        return {}
    return json.loads(chemin.read_text(encoding="utf-8"))


def router(cle: str, cles: dict) -> dict:
    """Retourne {'canal', 'competence', 'client'} ou lève LookupError."""
    if cle not in cles:
        raise LookupError(f"clé inconnue : {cle}")
    return cles[cle]
