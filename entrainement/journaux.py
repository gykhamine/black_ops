"""S'entraîner sur les journaux et sur /var.

    python3 -m entrainement.journaux [--activer] [--sans-releve]

1. Gravité d'un message : étiquette donnée par journald (PRIORITY), sources entières mises à part,
   référence à règles ; activé seulement s'il la bat.
2. Inhabituel : zones « journaux » et « var » (entrainement/zones.py).
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer

from collecte import base, var

from . import juger, zones
from .modeles_systeme import TAILLE_MAX, entrainer

MINIMUM = 200
EXEMPLES_MAX = 20000
CLASSES = ("erreur", "avertissement", "info")
_ERREUR = re.compile(r"error|fail|denied|fatal|panic|segfault|erreur|échec", re.I)
_AVERTIT = re.compile(r"warn|timeout|timed out|deprecated|retry", re.I)


def classe(priorite: int) -> str:
    return "erreur" if priorite <= 3 else "avertissement" if priorite == 4 else "info"


def regle(message: str) -> str:
    return "erreur" if _ERREUR.search(message) else "avertissement" if _AVERTIT.search(message) else "info"


def encoder(messages) -> np.ndarray:
    return HashingVectorizer(n_features=256, alternate_sign=False).transform(messages).toarray()


def gravite(db, activer: bool = False) -> str:
    # tous les relevés : la mémoire des messages grandit ; un même message ne compte qu'une fois
    lignes = db.execute("SELECT source, gabarit, min(priorite) FROM evenement_var WHERE priorite IS NOT NULL "
                        "GROUP BY source, gabarit ORDER BY max(releve_id) DESC, source, gabarit LIMIT ?",
                        (EXEMPLES_MAX,)).fetchall()
    sources = [l[0] for l in lignes]
    pli = np.array([zlib.crc32(s.encode()) % 4 for s in sources])
    y = np.array([classe(l[2]) for l in lignes], dtype=object)
    if len(lignes) < MINIMUM or len(set(pli)) < 2 or len(set(y)) < 2:
        return f"gravité : NON entraînée ({len(lignes)} messages étiquetés, {MINIMUM} requis)"
    messages = [l[1] for l in lignes]
    X = encoder(messages)
    prevu = np.empty(len(y), dtype=object)
    dossier = base.dossier_donnees() / "modeles"
    dossier.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for k in sorted(set(pli)):
            classes = sorted(set(y[pli != k]))
            if len(classes) < 2:
                prevu[pli == k] = classes[0]
                continue
            predire = entrainer("foret", X[pli != k], np.array([classes.index(v) for v in y[pli != k]]),
                                Path(tmp) / f"{k}.gy")
            prevu[pli == k] = [classes[int(i)] for i in predire(X[pli == k])]
    regles = np.array([regle(m) for m in messages], dtype=object)
    modules = np.array(pli)
    mesures, reference = juger.mesurer(y, prevu, modules), juger.mesurer(y, regles, modules)
    classes = sorted(set(y))
    candidat = dossier / "gravite_candidat.gy"
    entrainer("foret", X, np.array([classes.index(v) for v in y]), candidat)
    meta = Path(f"{candidat}.json")
    meta.write_text(json.dumps({"classes": classes}), encoding="utf-8")
    actif = dossier / "gravite_actif.gy"
    activable = juger.bat_la_reference(mesures, reference) and candidat.stat().st_size <= TAILLE_MAX
    etat = "NON activé : ne bat pas les règles ou trop gros"
    if activable and (activer or not actif.exists()):
        candidat.replace(actif)
        meta.replace(Path(f"{actif}.json"))
        etat = "activé"
    elif activable:
        etat = "activable (--activer)"
    return (f"gravité : {len(y)} messages, F1 macro {mesures['f1_macro']:.3f} (règles {reference['f1_macro']:.3f}) "
            f"-> {etat}")


def apprendre(db, activer: bool = False) -> list[str]:
    textes = [gravite(db, activer)]
    for zone in ("journaux", "var"):
        r = zones.entrainer_zone(db, zone)
        textes.append(f"{zone} : {r['exemples']} exemples, {len(r['inhabituels'])} inhabituel(s)" if r["entrainee"]
                      else f"{zone} : NON entraînée ({r['exemples']} exemples, {r['requis']} requis)")
        textes += [f"    {n}" for n in r.get("inhabituels", [])[:10]]
    return textes


if __name__ == "__main__":
    db = base.ouvrir()
    if "--sans-releve" not in sys.argv:
        print(var.resume(db, var.relever(db)))
    print("\n".join(apprendre(db, "--activer" in sys.argv)))
