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


def classer(tache: str, fiches: dict[str, list[str]]) -> list[tuple[str, float]]:
    """Experts du plus proche au moins proche : meilleure ressemblance avec l'un de leurs exemples.

    Les valeurs (chemins, textes cités) sont retirées : « copie 'a' » et « copie 'b' » se valent.
    À égalité, l'ordre de `fiches` décide.
    """
    from .langage import vecteur
    from .systeme import extraire

    voulu = vecteur(extraire(tache)[0])
    notes = [(nom, max((float(voulu @ vecteur(extraire(e)[0])) for e in exemples), default=0.0))
             for nom, exemples in fiches.items()]
    return sorted(notes, key=lambda n: -n[1])
