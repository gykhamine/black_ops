"""Filtre des exclusions (section 7, 11.5, 14)."""
from __future__ import annotations


def filtrer(plan: dict, exclusions: set[str]) -> dict:
    """Retire du plan ce que le demandeur n'a pas le droit d'utiliser."""
    actions = plan.get("actions", [])
    gardees = [a for a in actions if a.get("id") not in exclusions]
    return dict(plan, actions=gardees)
