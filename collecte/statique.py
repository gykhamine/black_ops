"""Actions et paramètres, sans exécuter les fonctions (README_PLAN.md, étape 1).

    python3 -m collecte.statique shutil

L'import d'un module exécute son code : il se fait dans un sous-processus.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys

from . import base, scenarios

_SONDE = r"""
import importlib, inspect, json, sys
module = sys.argv[1]
mod = importlib.import_module(module)
def fiche(nom, objet):
    try:
        sig = inspect.signature(objet)
    except (TypeError, ValueError):
        sig = None
    doc = (inspect.getdoc(objet) or "").strip().split("\n")[0]
    params = [] if sig is None else [
        {"nom": p.name, "genre": p.kind.name,
         "type_attendu": None if p.annotation is p.empty else str(p.annotation),
         "requis": int(p.default is p.empty and p.kind.name not in ("VAR_POSITIONAL", "VAR_KEYWORD")),
         "defaut": None if p.default is p.empty else repr(p.default).split(" at 0x")[0]}
        for p in sig.parameters.values()]
    return {"nom": nom, "description": doc, "signature": str(sig), "params": params}
actions = []
for nom, objet in inspect.getmembers(mod):
    if nom.startswith("_") or not (inspect.isroutine(objet) or inspect.isclass(objet)):
        continue
    actions.append(fiche(nom, objet))
    if inspect.isclass(objet):
        for m, f in inspect.getmembers(objet, inspect.isfunction):
            if not m.startswith("_"):
                actions.append(fiche(f"{nom}.{m}", f))
print(json.dumps(actions))
"""


def _sans_adresses(signature: str) -> str:
    """Les défauts comme <function x at 0x…> changent à chaque lancement."""
    return re.sub(r" at 0x[0-9a-f]+", "", signature)


def lire_module(module: str) -> list[dict]:
    r = subprocess.run([sys.executable, "-I", "-c", _SONDE, module], capture_output=True,
                       text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr[-500:])
    return json.loads(r.stdout)


def lire_commandes() -> list[dict]:
    """Commandes de la liste blanche : options lues dans leur --help, dans le bac."""
    from . import bac_a_sable
    actions = []
    for nom in scenarios.COMMANDES:
        entree = {"type": "commande", "nom": nom, "args": {"options": ["--help"]}}
        r = bac_a_sable.essayer(entree)
        if "echec_bac" in r:
            raise bac_a_sable.BacIndisponible(r["echec_bac"])
        aide = r.get("aide", "")
        options = sorted(set(re.findall(r"(?<![\w-])(--?[A-Za-z][\w-]*)", aide)))
        actions.append({"nom": nom, "description": scenarios.COMMANDES[nom]["description"],
                        "signature": " ".join(options),
                        "params": [{"nom": o, "genre": "OPTION", "type_attendu": None,
                                    "requis": 0, "defaut": None} for o in options]})
    return actions


def remplir(db, module: str) -> int:
    commandes = module == "commandes"
    fiches = lire_commandes() if commandes else lire_module(module)
    prefixe = "cmd:" if commandes else f"py:{module}."
    version = base.env_hash()
    for f in fiches:
        action_id = prefixe + f["nom"]
        for table in ("parametre", "appel"):
            db.execute(f"DELETE FROM {table} WHERE action_id=?", (action_id,))
        ligne = (
            action_id, "commande" if commandes else "python", "commandes" if commandes else module,
            f["nom"], f["description"], scenarios.effets(action_id),
            hashlib.sha256(f"{_sans_adresses(f['signature'])}|{version}".encode()).hexdigest())
        db.execute(
            "INSERT INTO action VALUES (?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "description=excluded.description, effets=excluded.effets, empreinte=excluded.empreinte", ligne)
        for position, p in enumerate(f["params"]):
            base.inserer(db, "parametre", {"action_id": action_id, "position": position, **p})
        if commandes:
            forme = f"{f['nom']} [options]"
        else:
            noms = ", ".join(p["nom"] for p in f["params"] if p["requis"])
            forme = f"{module}.{f['nom']}({noms})"
        base.inserer(db, "appel", {"action_id": action_id, "forme": forme})
    db.commit()
    return len(fiches)


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit("usage : python3 -m collecte.statique MODULE [...]")
    db = base.ouvrir()
    for m in sys.argv[1:]:
        print(f"{m} : {remplir(db, m)} actions")
