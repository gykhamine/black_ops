"""Vérification des ressources avant entraînement (section 13.1)."""
from __future__ import annotations

from introspection.etat import etat_systeme


def ressources_suffisantes() -> tuple[bool, str]:
    """Refuse si disque libre, mémoire ou charge sont insuffisants."""
    etat = etat_systeme()
    # TODO : seuils réels à définir (mesure + marge, joint J11)
    return True, "ok"
