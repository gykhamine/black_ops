"""Après un échec : classer la cause, observer en lecture seule, conclure. Rien n'est réexécuté à l'aveugle."""
from __future__ import annotations

import os
import re

from .diagnostic import classer
from .outils import appel_bash

PREFIXE = "boi"  # appels d'observation : ils ne sont pas des réponses à la demande
_CHEMIN = re.compile(r"(?:No such file or directory|Permission denied): '([^'\n]+)'")
_MODULE = re.compile(r"No module named '([\w.]+)'")
CONSEILS = {"paquet_manquant": "installer le paquet qui fournit le module, puis redemander",
            "fichier_absent": "vérifier le chemin dans la liste ci-dessus, puis redemander avec le bon nom",
            "mauvais_parametre": "préciser les valeurs entre guillemets",
            "valeur_invalide": "préciser les valeurs entre guillemets",
            "delai_depasse": "découper la demande en étapes plus courtes"}


def observer(rendu: str, numero: int) -> dict | None:
    """L'appel d'outil (lecture seule) qui éclaire l'échec, s'il y en a un."""
    if m := _CHEMIN.search(rendu):
        dossier = os.path.dirname(m.group(1)) or "."
        code = (f"import os\nd = {dossier!r}\n"
                "print(sorted(os.listdir(d)) if os.path.isdir(d) else 'dossier absent : ' + d)\n")
    elif m := _MODULE.search(rendu):
        code = f"import importlib.util\nprint(importlib.util.find_spec({m.group(1).split('.')[0]!r}))\n"
    else:
        return None
    return appel_bash(code, f"{PREFIXE}{numero}")


def conclure(echec: str, observation: str = "") -> str:
    cause = classer(echec)["type"]
    lignes = [echec.rstrip()]
    if observation:
        lignes.append(f"Observé : {observation.strip()}")
    lignes.append(f"Black Ops, réflexion : cause « {cause} » ; "
                  f"{CONSEILS.get(cause, 'cause non classée, lire l’erreur ci-dessus')}.")
    return "\n".join(lignes)
