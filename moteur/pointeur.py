"""Pointeur : le modèle note les fiches candidates (joint J1, section 29.3).

Remplace la récitation d'ID d'action : une action nouvelle n'oblige plus à
changer le vocabulaire du modèle ni à le réentraîner.
"""
from __future__ import annotations


def pointer(fiches_candidates: list[dict], intention: str) -> int | None:
    """Retourne l'index de la fiche retenue, ou None."""
    raise NotImplementedError
