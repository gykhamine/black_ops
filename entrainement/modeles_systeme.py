"""Modèles « l'appel va-t-il réussir, sinon pourquoi ? » avec les fonctions d'agentgy-lib.

    python3 -m entrainement.modeles_systeme [--activer]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

from collecte import base

from . import decouper, encoder, juger

LIB = Path(__file__).resolve().parent.parent / "agentgy-lib"
MODELES = {"arbre": "train_sklearn_dt", "foret": "train_sklearn_rf", "boosting": "train_sklearn_gbm"}
TAILLE_MAX = 10 * 1024 * 1024


def bibliotheque():
    """agentgy-lib : ses paquets `engine` et `IA` ne sont pas dans le projet."""
    for d in (LIB / "commun", LIB / "entrainement"):
        if str(d) not in sys.path:
            sys.path.append(str(d))
    from IA.train import sklearn_models
    return sklearn_models


def entrainer(nom: str, X, y, chemin: Path):
    """Entraîne et relit le .gy. Retourne la fonction de prédiction (codes)."""
    lib = bibliotheque()
    options = {"max_depth": 12} if nom != "boosting" else {}
    getattr(lib, MODELES[nom])(X, y, save_path=str(chemin), **options)
    clf, _, _ = lib._gy_to_sklearn(str(chemin))
    return clf.predict


def evaluer(cadre, dossier: Path) -> dict:
    """Référence à règles et modèles, chaque module mis à part à tour de rôle."""
    y = cadre["issue"].to_numpy()
    predictions = {n: np.empty(len(y), dtype=object) for n in ("regles", *MODELES)}
    latences = {n: [] for n in MODELES}
    for module, train, test in decouper.un_module_a_part(cadre):
        codage = encoder.table_codage(cadre[train])
        X_train, noms = encoder.encoder(cadre[train], codage)
        X_test, _ = encoder.encoder(cadre[test], codage)
        classes = sorted(set(y[train]))
        y_train = np.array([classes.index(v) for v in y[train]])
        predictions["regles"][test] = juger.regles(cadre[test])
        for nom in MODELES:
            predire = entrainer(nom, X_train, y_train, dossier / f"eval_{nom}_{module}.gy")
            predictions[nom][test] = [classes[int(i)] for i in predire(X_test)]
            for ligne in X_test[:50]:
                debut = time.perf_counter()
                predire(ligne[None, :])
                latences[nom].append((time.perf_counter() - debut) * 1000)
    rapport = {}
    modules = cadre["module"].to_numpy()
    for nom, p in predictions.items():
        rapport[nom] = juger.mesurer(y, p, modules)
        if nom in latences:
            rapport[nom]["latence_p95_ms"] = float(np.percentile(latences[nom], 95))
    return rapport


def construire(activer: bool = False) -> dict:
    """Évalue, entraîne le meilleur sur tout, et ne l'active que s'il bat les règles."""
    db = base.ouvrir()
    cadre = encoder.lire(db)
    dossier = base.dossier_donnees() / "modeles"
    dossier.mkdir(exist_ok=True)
    rapport = evaluer(cadre, dossier)
    meilleur = max(MODELES, key=lambda n: (rapport[n]["f1_macro"], rapport[n]["exactitude"]))

    codage = encoder.table_codage(cadre)
    X, noms = encoder.encoder(cadre, codage)
    classes = sorted(cadre["issue"].unique())
    chemin = dossier / "issue_candidat.gy"
    entrainer(meilleur, X, np.array([classes.index(v) for v in cadre["issue"]]), chemin)
    Path(f"{chemin}.codage.json").write_text(
        json.dumps({"codage": codage, "classes": classes, "colonnes": noms}, ensure_ascii=False),
        encoding="utf-8")

    bat = juger.bat_la_reference(rapport[meilleur], rapport["regles"])
    taille = chemin.stat().st_size
    resultat = {"essais": len(cadre), "modules": sorted(cadre["module"].unique()), "mesures": rapport,
                "meilleur": meilleur, "taille_octets": taille,
                "activable": bool(bat and taille <= TAILLE_MAX), "active": False}
    if activer and resultat["activable"]:
        chemin.replace(dossier / "issue_actif.gy")
        Path(f"{chemin}.codage.json").replace(dossier / "issue_actif.gy.codage.json")
        resultat["active"] = True
    (base.dossier_donnees() / "rapport_issue.json").write_text(
        json.dumps(resultat, ensure_ascii=False, indent=1), encoding="utf-8")
    return resultat


if __name__ == "__main__":
    r = construire("--activer" in sys.argv)
    print(juger.texte(r))
