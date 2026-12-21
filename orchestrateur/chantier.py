"""Chantier = arbre de tâches (section 11.5)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Tache:
    id: str
    competence: str
    plan: dict = field(default_factory=dict)
    parent: str | None = None
    enfants: list["Tache"] = field(default_factory=list)
    statut: str = "en_cours"
    erreur: str = ""


def decouper(demande: str, competence: str) -> Tache:
    """TODO (section 11.5) : découpage en tâches indépendantes (parallèle) + classe."""
    return Tache(id="t0", competence=competence)
