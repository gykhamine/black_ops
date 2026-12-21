"""Ouvrir et inspecter un sac Python en sous-processus (section 23.3, étape 30)."""
from __future__ import annotations

import importlib
import inspect
import json
import subprocess
import sys


def ouvrir(sac: str) -> dict:
    """Contenu d'un sac : fonctions et classes publiques avec signature."""
    module = importlib.import_module(sac)
    outils = {}
    for nom, obj in inspect.getmembers(module):
        if nom.startswith("_") or not (inspect.isfunction(obj) or inspect.isclass(obj)):
            continue
        try:
            outils[nom] = str(inspect.signature(obj))
        except (TypeError, ValueError):
            outils[nom] = "(...)"
    return outils


def ouvrir_isole(sac: str, delai: int = 15, memoire_max_mo: int = 500) -> dict:
    """Ouvre le sac dans un sous-processus (import exécute le module)."""
    code = f"import json,sys; sys.path.insert(0,''); from introspection.sac import ouvrir; print(json.dumps(ouvrir({sac!r})))"
    try:
        r = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True,
            errors="replace", timeout=delai,
        )
    except subprocess.TimeoutExpired:
        return {"erreur": "delai_depasse"}
    if r.returncode:
        return {"erreur": r.stderr[-500:]}
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"erreur": "sortie_invalide"}
