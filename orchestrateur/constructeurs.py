"""Constructeurs fonction et classe (section 11.5)."""
from __future__ import annotations


def constructeur_fonction(plan: dict) -> str:
    """Développe un plan en code Python déterministe (section 23.2)."""
    from moteur.chaine import GABARITS
    return GABARITS[plan["competence"]](plan)


def constructeur_classe(plan: dict) -> str:
    """TODO (section 11.5) : structure + une tâche par méthode."""
    raise NotImplementedError
