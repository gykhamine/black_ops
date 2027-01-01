"""Demande en plusieurs langues -> action.

    python3 -m entrainement.modele_langage [--activer]

Données : socle/langage/demandes.jsonl, plus les phrases françaises du projet.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from collecte import base, scenarios
from moteur.langage import normaliser, vecteur
from moteur.systeme import SEUIL, extraire, servibles

from . import modele_demande
from .modeles_systeme import bibliotheque

FICHIER = Path(__file__).resolve().parents[1] / "socle" / "langage" / "demandes.jsonl"
EXACTITUDE_MIN = 0.9
TESTS_MIN = 10  # par langue


def _cle(texte: str) -> str:
    return normaliser(extraire(texte)[0])


def lire(fichier: Path = FICHIER) -> list[dict]:
    """Une ligne fausse arrête tout, avec son numéro."""
    actions, lignes = servibles() | {"hors_liste"}, []
    for n, brut in enumerate(fichier.read_text(encoding="utf-8").split("\n"), 1):
        if not brut.strip():
            continue
        try:
            x = json.loads(brut)
            valide = (x["action"] in actions and x["jeu"] in ("train", "test")
                      and x["langue"].strip() and x["texte"].strip())
        except (ValueError, KeyError, TypeError, AttributeError):
            valide = False
        if not valide:
            raise ValueError(f"{fichier.name}, ligne {n} : invalide")
        lignes.append(x)
    return lignes


def jeux() -> tuple[list[dict], list[dict]]:
    lignes = lire()
    for jeu, source in zip(("train", "test"), modele_demande.jeux(modele_demande.exemples())):
        lignes += [{"action": a, "langue": "fr", "jeu": jeu,
                    "texte": t.replace("X", "'a.txt'").replace("Y", "'b'")}
                   for a, phrases in source.items() for t in phrases]
    train = [x for x in lignes if x["jeu"] == "train"]
    appris = {_cle(x["texte"]) for x in train}
    actions = {x["action"] for x in train}
    test = {(x["langue"], _cle(x["texte"])): x for x in lignes
            if x["jeu"] == "test" and x["action"] in actions and _cle(x["texte"]) not in appris}
    return train, list(test.values())


def construire(activer: bool = False) -> dict:
    lib = bibliotheque()
    train, test = jeux()
    classes = sorted({x["action"] for x in train})
    X = np.array([vecteur(extraire(x["texte"])[0]) for x in train])
    y = np.array([classes.index(x["action"]) for x in train])
    dossier = base.dossier_donnees() / "modeles"
    dossier.mkdir(exist_ok=True)
    chemin = dossier / "langage_candidat.gy"
    lib.train_sklearn_lr(X, y, C=20.0, save_path=str(chemin), forme="droite")
    clf, _, _ = lib._gy_to_sklearn(str(chemin))
    p = clf.predict_proba(np.array([vecteur(extraire(x["texte"])[0]) for x in test]))

    comptes, dangereuses = {x["langue"]: [0, 0] for x in train}, 0  # langue -> [justes, total]
    for ligne, x in zip(p, test):
        i = int(np.argmax(ligne))
        choisi = classes[int(clf.classes_[i])]
        compte = comptes.setdefault(x["langue"], [0, 0])
        compte[0] += choisi == x["action"]
        compte[1] += 1
        dangereuses += choisi != x["action"] and ligne[i] >= SEUIL and "supprime" in scenarios.effets(choisi)

    taille = chemin.stat().st_size
    r = {"langues": {l: {"exactitude": j / t if t else 0.0, "tests": t} for l, (j, t) in comptes.items()},
         "actions": len(classes), "suppressions_a_tort": int(dangereuses), "taille_octets": taille,
         "activable": bool(all(t >= TESTS_MIN and j / t >= EXACTITUDE_MIN for j, t in comptes.values())
                           and not dangereuses and taille <= 10 * 1024 * 1024),
         "active": False}
    Path(f"{chemin}.classes.json").write_text(json.dumps(classes), encoding="utf-8")
    if activer and r["activable"]:
        actif = dossier / "langage_actif.gy"
        if actif.exists():  # gardé pour revenir en arrière
            actif.replace(dossier / "langage_precedent.gy")
            Path(f"{actif}.classes.json").replace(dossier / "langage_precedent.gy.classes.json")
        chemin.replace(actif)
        Path(f"{chemin}.classes.json").replace(f"{actif}.classes.json")
        r["active"] = True
    return r


if __name__ == "__main__":
    print(json.dumps(construire("--activer" in sys.argv), ensure_ascii=False, indent=1))
