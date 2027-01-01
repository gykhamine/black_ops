"""Essais sur les fonctions du catalogue, uniquement dans le bac ; les effets sont observés.

    python3 -m entrainement.essais_catalogue [module …]

Une fonction est essayée si la valeur de chaque paramètre requis peut être devinée d'après son nom.
Reprend où il s'était arrêté. Sortie : donnees/catalogue/essais/<module>.jsonl
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from collecte import bac_a_sable, catalogue_geant as cat

# nom de paramètre -> (valeur, préparation dans le bac)
_FICHIER = ("a.txt", [["fichier", "a.txt"]])
_DOSSIER = ("d1", [["dossier", "d1"]])
_NOUVEAU = ("nouveau", [])
VALEURS = {
    **dict.fromkeys(("file", "filename", "fname", "src", "source", "fn", "infile"), _FICHIER),
    **dict.fromkeys(("path", "filepath"), _FICHIER),
    **dict.fromkeys(("dir", "directory", "dirname", "root_dir", "folder"), _DOSSIER),
    **dict.fromkeys(("dst", "dest", "destination", "outfile", "target"), _NOUVEAU),
    **dict.fromkeys(("s", "string", "text", "name", "word"), ("abc", [])),
    **dict.fromkeys(("n", "x", "i", "num", "size", "count"), (2, [])),
    **dict.fromkeys(("iterable", "seq", "sequence", "data", "values"), ([3, 1, 2], [])),
}


def preparer(module: str, fiche: dict) -> dict | None:
    requis = [p for p in fiche["params"] if p["requis"]]
    if fiche["prive"] or fiche["signature"] is None or any(p["nom"] not in VALEURS for p in requis):
        return None
    return {"type": "python", "module": module, "nom": fiche["nom"], "action_id": fiche["id"],
            "args": {p["nom"]: VALEURS[p["nom"]][0] for p in requis},
            "preparation": [e for p in requis for e in VALEURS[p["nom"]][1]]}


def _essayer(essai: dict) -> dict:
    r = bac_a_sable.essayer(essai, 20)
    delta = json.loads(r.get("delta_etat") or "{}")
    effets = [e for cle, e in (("crees", "cree"), ("modifies", "modifie"), ("supprimes", "supprime"))
              if delta.get(cle)]
    issue = ("delai_depasse" if r.get("delai_depasse") else "bac_ou_plantage" if "echec_bac" in r
             else "reussi" if r.get("code_retour") == 0 else "erreur")
    return {"id": essai["action_id"], "module": essai["module"], "nom": essai["nom"], "args": essai["args"],
            "issue": issue, "exception": r.get("exception"), "effets": effets, "description": ""}


def essayer_module(dossier, pool) -> int:
    meta = cat._lire_json(dossier / "module.json")
    if meta.get("etat") != "ok":
        return 0
    sortie = cat.racine() / "essais" / f"{dossier.name}.jsonl"
    marque = cat.racine() / "essais" / f"{dossier.name}.empreinte"
    if marque.exists() and marque.read_text() == meta["empreinte"]:
        return 0
    essais = [e for f in cat._lire_lignes(dossier / "fonctions.jsonl") if (e := preparer(meta["nom"], f))]
    if essais:
        cat._ecrire_lignes(sortie, list(pool.map(_essayer, essais)))
    cat._ecrire(marque, meta["empreinte"])
    return len(essais)


def essayer_tout(modules: list[str] | None = None) -> dict:
    bac_a_sable.isolation()  # sans bac : BacIndisponible, rien n'est exécuté
    base_modules = cat.racine() / "modules"
    dossiers = ([base_modules / cat._nom_dossier(m) for m in modules] if modules
                else sorted(base_modules.glob("*")))
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
        total = sum(essayer_module(d, pool) for d in dossiers)
    return {"modules": len(dossiers), "essais": total}


if __name__ == "__main__":
    print(essayer_tout(sys.argv[1:] or None))
