"""Actions composables tirées de l'introspection : fonctions essayées dans le bac avec succès, sans effet observé.

Un essai ne prouve pas l'innocuité : une candidate n'entre dans la composition que si vous l'ajoutez à
catalogue/actions_admises.txt (une par ligne).

    python3 -m moteur.actions_introspection        # liste les candidates
"""
from __future__ import annotations

import json
from pathlib import Path

from collecte import catalogue_geant as cat, scenarios

ADMISES = Path(__file__).resolve().parents[1] / "catalogue" / "actions_admises.txt"
ROLES = {**dict.fromkeys(("file", "filename", "fname", "fn", "infile", "path", "filepath", "src", "source"), "fichier"),
         **dict.fromkeys(("dir", "directory", "dirname", "root_dir", "folder"), "dossier")}


def candidates() -> dict[str, dict]:
    """id -> {module, nom, param, role}. Un seul paramètre requis, positionnel, qui est un chemin."""
    resultat = {}
    for fichier in sorted((cat.racine() / "essais").glob("*.jsonl")):
        fiches = {f["nom"]: f for f in cat._lire_lignes(cat.racine() / "modules" / fichier.stem / "fonctions.jsonl")}
        for e in cat._lire_lignes(fichier):
            fiche = fiches.get(e["nom"])
            if e["issue"] != "reussi" or e["effets"] or not fiche or "." in e["module"]:
                continue
            requis = [p for p in fiche["params"] if p["requis"]]
            if len(requis) != 1 or requis[0]["nom"] not in ROLES or not requis[0]["genre"].startswith("POSITIONAL"):
                continue
            resultat[f"py:{e['module']}.{e['nom']}"] = {
                "module": e["module"], "nom": e["nom"], "param": requis[0]["nom"], "role": ROLES[requis[0]["nom"]]}
    return resultat


def charger() -> None:
    """Ajoute les candidates admises aux actions servies. Sans fichier : rien ne change."""
    try:
        admises = {x.strip() for x in ADMISES.read_text(encoding="utf-8").splitlines() if x.strip()}
    except FileNotFoundError:
        return
    for action_id, c in candidates().items():
        if action_id in admises:
            scenarios.ACTIONS.setdefault(c["module"], {}).setdefault(
                c["nom"], {"params": {c["param"]: c["role"]}, "effets": "lit", "fixes": {}, "appris": True})


if __name__ == "__main__":
    print("\n".join(candidates()) or "aucune candidate : lancez d'abord les essais du catalogue")
