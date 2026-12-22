"""Une fonction injecter() et une fonction annuler() par faute."""
from __future__ import annotations

import json
import socket
from typing import Callable

from .services import Exercice, systemctl


def _reference(ex: Exercice) -> dict:
    return json.loads(ex.reference.read_text(encoding="utf-8"))


def _restaurer(ex: Exercice, cle: str) -> None:
    f = _reference(ex)[cle]
    getattr(ex, cle).chmod(0o600)
    getattr(ex, cle).write_text(f["texte"], encoding="utf-8")
    getattr(ex, cle).chmod(f["mode"])


def injecter_chemin(ex: Exercice) -> Callable:
    texte = ex.unite.read_text(encoding="utf-8")
    ex.unite.write_text(texte.replace(str(ex.programme), str(ex.programme) + ".absent"), encoding="utf-8")
    return lambda: None


def annuler_chemin(ex: Exercice) -> None:
    _restaurer(ex, "unite")


def injecter_droits(ex: Exercice) -> Callable:
    ex.config.chmod(0o000)
    return lambda: None


def annuler_droits(ex: Exercice) -> None:
    ex.config.chmod(_reference(ex)["config"]["mode"])


def injecter_port(ex: Exercice) -> Callable:
    """Un intrus prend le port. Retourne de quoi le libérer."""
    port = json.loads(ex.config.read_text(encoding="utf-8"))["port"]
    systemctl("stop", "--", ex.nom)
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    s.listen()
    return s.close


def annuler_port(ex: Exercice) -> None:
    _restaurer(ex, "config")


def injecter_configuration(ex: Exercice) -> Callable:
    texte = ex.config.read_text(encoding="utf-8")
    ex.config.write_text(texte[:-1] + ", port: }", encoding="utf-8")
    return lambda: None


def annuler_configuration(ex: Exercice) -> None:
    _restaurer(ex, "config")


def rien(ex: Exercice) -> Callable:
    return lambda: None


FAUTES = {
    "chemin": (injecter_chemin, annuler_chemin),
    "droits": (injecter_droits, annuler_droits),
    "port": (injecter_port, annuler_port),
    "configuration": (injecter_configuration, annuler_configuration),
    "aucune": (rien, rien),
}
