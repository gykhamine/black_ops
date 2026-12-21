"""Des logs à la correction (section 19.3, 21.4).

Applique d'abord des règles fixes ; le modèle n'intervient que si aucune ne suffit.
"""
from __future__ import annotations

REGLES = [
    ("ModuleNotFoundError", "paquet_manquant"),
    ("FileNotFoundError", "fichier_absent"),
    ("TypeError", "mauvais_parametre"),
    ("ValueError", "valeur_invalide"),
    ("TimeoutExpired", "delai_depasse"),
]


def classer(erreur: str) -> dict:
    """Retourne {'type', 'suite'} selon la table 19.3 / 21.4."""
    for motif, type_ in REGLES:
        if motif in erreur:
            return {"type": type_, "suite": "corriger_et_retester"}
    return {"type": "inconnu", "suite": "signaler"}
