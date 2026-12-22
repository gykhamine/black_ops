"""Modèle « cause et contexte -> réparation » (README_APPRENTISSAGE.md, étape 5).

    python3 -m entrainement.actions [--activer]
"""
from __future__ import annotations

import sys

from collecte import base
from exercices import reparations

from . import causes, juger


def _regles(e: dict) -> str:
    return reparations.ATTENDUE.get(causes.regles(e), "rien")


def _avec_cause(e: dict, cause: str) -> dict:
    """La cause devient un symptôme de plus."""
    return {**e, "gabarits": [*e["gabarits"], f"cause:{cause}"]}


if __name__ == "__main__":
    # à l'entraînement, la cause est connue ; à l'usage, elle vient du modèle des causes
    episodes = [_avec_cause(e, e["faute"]) for e in causes.lire(base.ouvrir())]
    print(juger.texte(causes.mesurer_et_construire(episodes, "reparation", "arbre", _regles, "actions",
                                                   "--activer" in sys.argv)))
