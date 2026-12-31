"""Demande en français -> action (README_PLAN.md, étape 5).

    python3 -m entrainement.modele_demande [--activer]

Le plan citait train_slm_classifier : il n'accepte que ses tâches fixes
(émotion, humeur...), pas des actions. On utilise train_sklearn_lr sur des
n-grammes de caractères.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from collecte import base, scenarios
from collecte.demandes import ENTRAINEMENT, EVALUATION
from moteur.systeme import SEUIL, vecteur

from .modeles_systeme import bibliotheque


# Un appel faux est pire qu'un refus : battre la référence ne suffit pas.
EXACTITUDE_MIN = 0.9


def _jeu(source: dict, classes: list):
    textes = [(t.replace("X", "'a.txt'").replace("Y", "'b'"), classes.index(a))
              for a, liste in source.items() for t in liste]
    return np.array([vecteur(t) for t, _ in textes]), np.array([c for _, c in textes])


def _reference(X_train, y_train, X_test):
    """À battre : la phrase d'entraînement la plus proche."""
    norme = lambda M: M / np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1e-12)
    return y_train[np.argmax(norme(X_test) @ norme(X_train).T, axis=1)]


def exemples() -> list[dict]:
    """Demandes refusées puis étiquetées (entrainement/apprendre_demandes.py)."""
    try:
        texte = (base.dossier_donnees() / "exemples_demandes.jsonl").read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    return [json.loads(x) for x in texte.splitlines() if x.strip()]


def jeux(ajouts: list[dict]) -> tuple[dict, dict]:
    """(entraînement, évaluation). Une action nouvelle demande 3 phrases apprises et 2 de test."""
    train = {a: list(t) for a, t in ENTRAINEMENT.items()}
    test = {a: list(t) for a, t in EVALUATION.items()}
    nouveaux = {e["action"] for e in ajouts} - set(train)
    admis = {a for a in nouveaux
             if sum(e["action"] == a and e["jeu"] == "train" for e in ajouts) >= 3
             and sum(e["action"] == a and e["jeu"] == "test" for e in ajouts) >= 2}
    for e in ajouts:
        if e["action"] in ENTRAINEMENT or e["action"] in admis:
            (train if e["jeu"] == "train" else test).setdefault(e["action"], []).append(e["phrase"])
    return train, test


def _juger(clf, classes: list, test: dict) -> tuple[float, int]:
    """(exactitude, suppressions à tort) ; une classe inconnue du modèle compte comme fausse."""
    textes = [(t.replace("X", "'a.txt'").replace("Y", "'b'"), a) for a, liste in test.items() for t in liste]
    p = clf.predict_proba(np.array([vecteur(t) for t, _ in textes]))
    justes, dangereuses = 0, 0
    for ligne, (_, voulu) in zip(p, textes):
        i = int(np.argmax(ligne))
        choisi = classes[int(clf.classes_[i])]
        justes += choisi == voulu
        dangereuses += choisi != voulu and ligne[i] >= SEUIL and "supprime" in scenarios.effets(choisi)
    return justes / len(textes), int(dangereuses)


def construire(activer: bool = False) -> dict:
    lib = bibliotheque()
    train, test = jeux(exemples())
    classes = sorted(train)
    X, y = _jeu(train, classes)
    X_test, y_test = _jeu({a: t for a, t in test.items() if a in classes}, classes)
    dossier = base.dossier_donnees() / "modeles"
    dossier.mkdir(exist_ok=True)
    chemin = dossier / "demande_candidat.gy"
    lib.train_sklearn_lr(X, y, C=20.0, save_path=str(chemin), forme="droite")
    clf, _, _ = lib._gy_to_sklearn(str(chemin))
    exactitude, dangereuses = _juger(clf, classes, test)
    reference = float(np.mean(_reference(X, y, X_test) == y_test))
    taille = chemin.stat().st_size

    # Comparaison à la version en service, sur les mêmes phrases.
    actif = dossier / "demande_actif.gy"
    en_service, progres, limite = None, True, len(y_test)  # première version : seuil seul
    if actif.exists():
        anciennes = json.loads(Path(f"{actif}.classes.json").read_text(encoding="utf-8"))
        en_service, limite = _juger(lib._gy_to_sklearn(str(actif))[0], anciennes, test)
        progres = exactitude > en_service or (exactitude == en_service and len(classes) > len(anciennes))

    r = {"exactitude": exactitude, "reference": reference, "en_service": en_service,
         "suppressions_a_tort": dangereuses, "formulations_inedites": len(y_test),
         "actions": len(classes), "taille_octets": taille,
         "activable": bool(exactitude >= EXACTITUDE_MIN and exactitude > reference and progres
                           and dangereuses <= limite and taille <= 10 * 1024 * 1024), "active": False}
    Path(f"{chemin}.classes.json").write_text(json.dumps(classes), encoding="utf-8")
    if activer and r["activable"]:
        if actif.exists():  # gardé pour « retour »
            actif.replace(dossier / "demande_precedent.gy")
            Path(f"{actif}.classes.json").replace(dossier / "demande_precedent.gy.classes.json")
        chemin.replace(actif)
        Path(f"{chemin}.classes.json").replace(f"{actif}.classes.json")
        r["active"] = True
    return r


if __name__ == "__main__":
    print(json.dumps(construire("--activer" in sys.argv), ensure_ascii=False, indent=1))
