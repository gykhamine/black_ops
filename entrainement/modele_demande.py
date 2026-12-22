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

from collecte import base
from collecte.demandes import ENTRAINEMENT, EVALUATION
from moteur.systeme import vecteur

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


def construire(activer: bool = False) -> dict:
    lib = bibliotheque()
    classes = sorted(ENTRAINEMENT)
    X, y = _jeu(ENTRAINEMENT, classes)
    X_test, y_test = _jeu(EVALUATION, classes)
    dossier = base.dossier_donnees() / "modeles"
    dossier.mkdir(exist_ok=True)
    chemin = dossier / "demande_candidat.gy"
    lib.train_sklearn_lr(X, y, C=20.0, save_path=str(chemin), forme="droite")
    clf, _, _ = lib._gy_to_sklearn(str(chemin))
    exactitude = float(np.mean(clf.predict(X_test) == y_test))
    reference = float(np.mean(_reference(X, y, X_test) == y_test))
    taille = chemin.stat().st_size
    r = {"exactitude": exactitude, "reference": reference, "formulations_inedites": len(y_test),
         "taille_octets": taille,
         "activable": exactitude >= EXACTITUDE_MIN and exactitude > reference and taille <= 10 * 1024 * 1024, "active": False}
    Path(f"{chemin}.classes.json").write_text(json.dumps(classes), encoding="utf-8")
    if activer and r["activable"]:
        chemin.replace(dossier / "demande_actif.gy")
        Path(f"{chemin}.classes.json").replace(dossier / "demande_actif.gy.classes.json")
        r["active"] = True
    return r


if __name__ == "__main__":
    print(json.dumps(construire("--activer" in sys.argv), ensure_ascii=False, indent=1))
