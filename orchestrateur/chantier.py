"""Chantier = arbre de tâches (section 11.5). Le plan : une demande -> de petites tâches ordonnées."""
from __future__ import annotations

from dataclasses import dataclass, field

from moteur.chaine import Refus, lire_arguments
from moteur.composition import morceaux


@dataclass
class Tache:
    id: str
    competence: str
    plan: dict = field(default_factory=dict)
    parent: str | None = None
    enfants: list["Tache"] = field(default_factory=list)
    statut: str = "en_cours"
    erreur: str = ""


def _appel_structure(demande: str) -> bool:
    try:
        lire_arguments(demande)
    except Refus:
        return False
    return True


def decouper(demande: str, competence: str = "chantier") -> Tache:
    """Racine et une tâche par action demandée. Un appel structuré reste entier."""
    demande = (demande or "").strip()
    racine = Tache(id="t0", competence=competence, plan={"demande": demande})
    parties = [demande] if _appel_structure(demande) else morceaux(demande)
    racine.enfants = [Tache(id=f"t{n}", competence="", parent="t0", plan={"demande": partie})
                      for n, partie in enumerate(parties, 1) if partie]
    return racine
