"""Assemblage du code à partir du plan (section 5, 11.5, 16.4, 23.2).

Règles fixes : imports DANS la fonction, fichier temporaire + renommage,
délai sur chaque commande, contrôle du code de retour.
"""
from __future__ import annotations

from .masquage import demasquer


def assembler(plan: dict, gabarit: callable, table_masquage: dict | None = None) -> str:
    """Développe un plan en code Python déterministe."""
    code = gabarit(plan)
    if table_masquage:
        code = demasquer(code, table_masquage)
    return code
