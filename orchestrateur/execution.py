"""Exécution parallèle, délais, annulation (section 11.5)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

MAX_TACHES_PARALLELES = 4  # à confirmer (17.6)


def executer_en_parallele(taches, fonction, max_workers: int = MAX_TACHES_PARALLELES):
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(fonction, taches))
