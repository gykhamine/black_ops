"""Validation des exemples (section 13 étape 3, 19.2)."""
from __future__ import annotations


def valider(exemple: dict, verifier=None) -> bool:
    """Seuls les exemples exécutés avec succès, ou refusés comme prévu, sont gardés."""
    if verifier is None:
        return bool(exemple.get("ok"))
    return bool(verifier(exemple))
