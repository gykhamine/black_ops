"""Datasets demande -> appel, tirés du catalogue, des essais et de l'usage réel.

    python3 -m entrainement.datasets_catalogue

Sortie : donnees/datasets/{train,eval}.jsonl. Une demande en français n'existe que si la
description a été remplie (dans le fichier d'essais ou la fiche), ou si elle vient de l'usage.
L'usage n'entre que validé à la main (entrainement/usage.py).
"""
from __future__ import annotations

import json
import shlex
import zlib

from collecte import base, catalogue_geant as cat
from entrainement import usage


def _appel(e: dict) -> str:
    args = ", ".join(f"{k}={v!r}" for k, v in e["args"].items())
    return f"{e['module']}.{e['nom']}({args})"


def _code_usage(commande: str) -> tuple[str, str]:
    """(langage, code) : le Python enveloppé dans « python3 -c » redevient du Python."""
    try:
        mots = shlex.split(commande)
    except ValueError:
        mots = []
    if len(mots) == 3 and mots[:2] == ["python3", "-c"]:
        return "python", mots[2]
    return "bash", commande


def exemples() -> list[dict]:
    sortie = []
    for fichier in sorted((cat.racine() / "essais").glob("*.jsonl")):
        module = fichier.stem
        descriptions = {f["id"]: f["description"] for f in
                        cat._lire_lignes(cat.racine() / "modules" / module / "fonctions.jsonl")}
        for e in cat._lire_lignes(fichier):
            if e["issue"] != "reussi":
                continue
            appel = _appel(e)
            code = f"import {e['module']}\n{appel}\n"
            sortie.append({"demande": appel, "code": code, "langage": "python", "source": "essai", "id": e["id"]})
            if texte := (e["description"] or descriptions.get(e["id"])):
                sortie.append({"demande": texte, "code": code, "langage": "python", "source": "description", "id": e["id"]})
    avis = usage.validations()
    for r in usage.lignes():
        if avis.get(r["id"]) and "<SECRET>" not in r["commande"] and "<CLE_PRIVEE>" not in r["commande"]:
            langage, code = _code_usage(r["commande"])
            sortie.append({"demande": r["demande"], "code": code, "langage": langage, "source": "usage", "id": r["id"]})
    return sortie


def construire() -> dict:
    dossier = base.dossier_donnees() / "datasets"
    uniques = {(x["demande"], x["code"]): x for x in exemples()}.values()
    jeux = {"train": [], "eval": []}
    for x in uniques:  # un même code reste toujours dans le même jeu
        jeux["eval" if zlib.crc32(x["code"].strip().encode()) % 5 == 0 else "train"].append(x)
    for nom, lignes in jeux.items():
        cat._ecrire(dossier / f"{nom}.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes))
    return {n: len(l) for n, l in jeux.items()}


if __name__ == "__main__":
    print(construire())
