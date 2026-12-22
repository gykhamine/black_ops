"""Séparation par module entier, avant tout appel à un modèle."""
from __future__ import annotations


def un_module_a_part(cadre):
    """Pour chaque module : (module, masque d'entraînement, masque de test)."""
    modules = sorted(cadre["module"].unique())
    if len(modules) < 2:
        raise ValueError("il faut au moins deux modules pour mesurer la généralisation")
    for module in modules:
        test = (cadre["module"] == module).to_numpy()
        yield module, ~test, test
