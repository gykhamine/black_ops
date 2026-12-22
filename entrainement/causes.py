"""Modèle « symptômes -> cause » (README_APPRENTISSAGE.md, étape 4).

    python3 -m entrainement.causes [--activer]

Mesure : chaque service d'exercice mis à part à tour de rôle. Référence : les règles du superviseur.
Le modèle n'est activé que s'il les bat.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import numpy as np

from collecte import base
from moteur import superviseur

from . import juger
from .modeles_systeme import TAILLE_MAX, bibliotheque, entrainer

INCONNUE = "cause inconnue"
MINIMUM = 20
REGLES = {"fichier ou dossier absent": "chemin", "permission refusée": "droits",
          "port déjà occupé": "port", "configuration invalide": "configuration"}


def lire(db) -> list[dict]:
    return [{**json.loads(s), "faute": f, "variante": v, "reparation": r} for s, f, v, r in db.execute(
        "SELECT symptomes, faute, variante, reparation FROM episode WHERE repare=1 ORDER BY id")]


def vocabulaire(episodes) -> list[str]:
    mots = set()
    for e in episodes:
        mots |= {f"journal={g}" for g in e["gabarits"]}
        mots |= {f"etat={e['etat']}", f"resultat={e['resultat']}", f"code={e['code_sortie']}"}
        mots |= set(e["changements"])
    return sorted(mots)


def presents(e: dict) -> set[str]:
    return ({f"journal={g}" for g in e["gabarits"]}
            | {f"etat={e['etat']}", f"resultat={e['resultat']}", f"code={e['code_sortie']}"}
            | {k for k, v in e["changements"].items() if v})


def encoder(episodes, mots) -> np.ndarray:
    return np.array([[float(m in presents(e)) for m in mots] for e in episodes])


def regles(e: dict) -> str:
    if e["etat"] == "en_cours":
        return "aucune"
    return REGLES.get(superviseur.cause(e["journal"], e["resultat"])[0], INCONNUE)


def mesurer_et_construire(episodes, cible: str, nom_modele: str, reference, fichier: str, activer: bool) -> dict:
    """Commun aux causes et aux réparations."""
    if len(episodes) < MINIMUM or len({e["variante"] for e in episodes}) < 2:
        raise SystemExit(f"pas assez d'épisodes réparés ({len(episodes)}, {MINIMUM} au moins, 2 services)")
    y = np.array([e[cible] for e in episodes], dtype=object)
    variantes = np.array([e["variante"] for e in episodes])
    prevu = np.empty(len(y), dtype=object)
    dossier = base.dossier_donnees() / "modeles"
    dossier.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for v in sorted(set(variantes)):
            train = [e for e, m in zip(episodes, variantes != v) if m]
            test = [e for e, m in zip(episodes, variantes == v) if m]
            mots, classes = vocabulaire(train), sorted({e[cible] for e in train})
            predire = entrainer(nom_modele, encoder(train, mots), np.array([classes.index(e[cible]) for e in train]),
                                Path(tmp) / f"{v}.gy")
            prevu[variantes == v] = [classes[int(i)] for i in predire(encoder(test, mots))]
    base_regles = np.array([reference(e) for e in episodes], dtype=object)
    mesures = {"regles": juger.mesurer(y, base_regles, variantes), nom_modele: juger.mesurer(y, prevu, variantes)}

    mots, classes = vocabulaire(episodes), sorted(set(y))
    candidat = dossier / f"{fichier}_candidat.gy"
    entrainer(nom_modele, encoder(episodes, mots), np.array([classes.index(v) for v in y]), candidat)
    meta = Path(f"{candidat}.json")
    meta.write_text(json.dumps({"mots": mots, "classes": classes}, ensure_ascii=False), encoding="utf-8")
    activable = bool(juger.bat_la_reference(mesures[nom_modele], mesures["regles"])
                     and candidat.stat().st_size <= TAILLE_MAX)
    if activer and activable:
        candidat.replace(dossier / f"{fichier}_actif.gy")
        meta.replace(dossier / f"{fichier}_actif.gy.json")
    return {"essais": len(episodes), "modules": sorted(set(variantes.tolist())), "mesures": mesures,
            "meilleur": nom_modele, "taille_octets": (dossier / f"{fichier}_actif.gy" if activer and activable
                                                      else candidat).stat().st_size,
            "activable": activable, "active": bool(activer and activable)}


def predire(fichier: str, e: dict) -> str | None:
    """Prédiction du modèle actif, None s'il n'y en a pas. Rien de connu -> cause inconnue."""
    chemin = base.dossier_donnees() / "modeles" / f"{fichier}_actif.gy"
    if not chemin.exists():
        return None
    meta = json.loads(Path(f"{chemin}.json").read_text(encoding="utf-8"))
    x = encoder([e], meta["mots"])
    if e["etat"] != "en_cours" and not any(e["changements"].values()) \
            and not any(m.startswith("journal=") and x[0, i] for i, m in enumerate(meta["mots"])):
        return INCONNUE
    clf, _, _ = bibliotheque()._gy_to_sklearn(str(chemin))
    return meta["classes"][int(clf.predict(x)[0])]


if __name__ == "__main__":
    print(juger.texte(mesurer_et_construire(lire(base.ouvrir()), "faute", "foret", regles, "causes",
                                            "--activer" in sys.argv)))
