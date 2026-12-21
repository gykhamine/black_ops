"""Détection Python vs langue naturelle (section 11.5, 20.1)."""
from __future__ import annotations

import ast
import json


def detecter(entree: str) -> str:
    """Retourne 'python' ou 'naturel'."""
    entree = (entree or "").strip()
    if not entree:
        return "naturel"
    # Essai JSON (contexte balisé) d'abord
    try:
        json.loads(entree)
        return "python"
    except json.JSONDecodeError:
        pass
    # Essai Python
    try:
        ast.parse(entree)
        return "python"
    except SyntaxError:
        return "naturel"
