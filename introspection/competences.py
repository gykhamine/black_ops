"""Découverte des compétences (section 24.2)."""
from __future__ import annotations

TYPES_GRAINE = [
    "dossier", "fichier", "image", "pdf", "audio", "video",
    "tableau", "texte", "archive", "processus", "base", "reseau",
]


def typer_action(action: dict) -> str:
    """TODO (étape 36) : type d'objet humain ou 'inconnu', jamais deviné."""
    return "inconnu"


def decouvrir(catalogue: list[dict]) -> list[dict]:
    """TODO (étape 37) : graphe types-actions, regroupement, slug stable."""
    return []
