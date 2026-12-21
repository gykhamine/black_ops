"""Inférence des micro-modèles (section 11.7, 23.3, 25).

Le modèle ne produit que des ID d'actions (ou pointeurs, joint J1) et des
paramètres ; l'assembleur développe en code de façon déterministe.
"""
from __future__ import annotations


def inferer(modele, entree: str, masque: set[str]) -> dict:
    """TODO (étape 33) : décodage contraint par sac ; aucun ID hors du sac ouvert."""
    raise NotImplementedError
