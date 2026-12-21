"""Registre des modèles chargés et échange de version (section 11.7, 22.5).

RegistreBorne corrige le joint J4 : pas d'éviction du modèle qu'on vient de
charger, pas de chargement sous le verrou global.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Callable


class Registre:
    """Registre simple (11.7) pour usage interne."""

    def __init__(self, charger: Callable):
        self._charger = charger
        self._actifs: dict = {}
        self._verrou = threading.Lock()

    def prendre(self, competence: str):
        try:
            return self._actifs[competence]
        except KeyError:
            raise LookupError(f"aucun modèle actif : {competence}") from None

    def activer(self, competence: str, version) -> None:
        neuf = self._charger(competence, version)  # hors verrou
        with self._verrou:
            self._actifs[competence] = neuf

    def retirer(self, competence: str) -> None:
        with self._verrou:
            self._actifs.pop(competence, None)


class RegistreBorne:
    """Cache LRU borné en octets (22.5, J4).

    Correction : on charge HORS verrou, puis on insère ; l'éviction ne peut
    pas toucher une entrée dont le compteur d'usage est > 0, et on ne charge
    jamais un modèle qu'on doit évincer dans la foulée.
    """

    def __init__(self, charger: Callable, budget_octets: int):
        self._charger = charger
        self._budget = budget_octets
        self._modeles: "OrderedDict[str, list]" = OrderedDict()
        self._verrou = threading.Lock()

    def prendre(self, competence: str):
        # 1) Tentative rapide sous verrou (entrée existante)
        with self._verrou:
            if competence in self._modeles:
                self._modeles.move_to_end(competence)
                entree = self._modeles[competence]
                entree[2] += 1
                return entree
        # 2) Chargement HORS verrou
        modele, taille = self._charger(competence)
        entree = [modele, taille, 1]
        # 3) Insertion sous verrou, éviction des plus anciens non utilisés
        with self._verrou:
            if competence in self._modeles:  # course perdue : un autre a chargé
                self._modeles.move_to_end(competence)
                existante = self._modeles[competence]
                existante[2] += 1
                return existante
            self._modeles[competence] = entree
            try:
                self._evincer(sauf=competence)
            except MemoryError:
                self._modeles.pop(competence, None)
                raise
        return entree

    def rendre(self, entree) -> None:
        with self._verrou:
            entree[2] -= 1

    def _evincer(self, sauf: str) -> None:
        while sum(e[1] for e in self._modeles.values()) > self._budget:
            libre = next(
                (c for c, e in self._modeles.items() if c != sauf and e[2] == 0),
                None,
            )
            if libre is None:
                raise MemoryError("budget dépassé : tous les modèles sont en cours d'usage")
            del self._modeles[libre]
