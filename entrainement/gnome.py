"""S'exercer sur GNOME et apprendre à retrouver quoi manipuler à partir d'une demande.

    python3 -m entrainement.gnome                  relève, s'exerce, mesure
    python3 -m entrainement.gnome chercher "..."   les 5 éléments les plus proches de la demande

L'exercice écrit les réglages avec GSETTINGS_BACKEND=memory : le bureau réel n'est pas modifié.
La recherche est un TF-IDF sur les descriptions (pas un réseau de neurones) ; elle est mesurée en
retrouvant chaque réglage à partir de sa description longue, qui n'est pas indexée.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from collecte import base
from collecte import gnome as collecte


def essais_a_faire(db) -> list[tuple[str, str, str]]:
    essais = []
    for schema, cle, detail in db.execute("SELECT cible, nom, detail FROM element_gnome WHERE genre='reglage'"):
        d = json.loads(detail)
        if d["type"] == "b":
            essais += [(schema, cle, v) for v in ("true", "false")]
        elif d["choix"]:
            essais += [(schema, cle, repr(v)) for v in [*d["choix"], "valeur-inexistante"]]
    return essais


def _essayer(essais):
    """Dans un processus à part, dont les réglages restent en mémoire."""
    from moteur import gnome
    for schema, cle, valeur in essais:
        try:
            gnome.regler(schema, cle, valeur)
            yield schema, cle, valeur, int(gnome.lire(schema, cle).strip("'") == valeur.strip("'"))
        except Exception:  # valeur ou réglage refusé : c'est ce qu'on apprend
            yield schema, cle, valeur, 0


def pratiquer(db) -> str:
    deja = set(db.execute("SELECT schema, cle, valeur FROM essai_gnome"))
    a_faire = [e for e in essais_a_faire(db) if e not in deja]
    if a_faire:
        r = subprocess.run([sys.executable, "-m", "entrainement.gnome", "--essayer"], cwd=collecte.RACINE,
                           input=json.dumps(a_faire), capture_output=True, text=True, timeout=900,
                           env={**os.environ, "GSETTINGS_BACKEND": "memory"})
        db.executemany("INSERT OR REPLACE INTO essai_gnome VALUES (?,?,?,?)",
                       [json.loads(l) for l in r.stdout.splitlines() if l.startswith("[")])
        db.commit()
    total, ok = db.execute("SELECT count(*), coalesce(sum(acceptee), 0) FROM essai_gnome").fetchone()
    return f"exercices GNOME : {total} écritures essayées en mémoire, {ok} acceptées"


def _index(db):
    lignes = db.execute("SELECT genre, cible, nom, resume, description, detail FROM element_gnome "
                        "ORDER BY genre, cible, nom").fetchall()
    documents = [f"{g} {c} {n} {r}".replace(".", " ").replace("-", " ").replace("_", " ")
                 for g, c, n, r, _, _ in lignes]
    vecteur = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, max_features=60000,
                              dtype=np.float32)
    return lignes, vecteur, vecteur.fit_transform(documents)


def chercher(db, demande: str, n: int = 5) -> list[tuple[str, str, str]]:
    lignes, vecteur, matrice = _index(db)
    scores = (matrice @ vecteur.transform([demande]).T).toarray().ravel()
    return [lignes[i][:3] for i in np.argsort(-scores, kind="stable")[:n] if scores[i] > 0]


def mesurer(db, limite: int = 500) -> str:
    lignes, vecteur, matrice = _index(db)
    cas = [(i, l[4]) for i, l in enumerate(lignes) if l[0] == "reglage" and l[4] and l[4] != l[3]][:limite]
    if not cas:
        return "recherche GNOME : aucune description pour mesurer"
    scores = (vecteur.transform([d for _, d in cas]) @ matrice.T).toarray()
    rangs = np.array([(s > s[i]).sum() for s, (i, _) in zip(scores, cas)])
    return (f"recherche GNOME : {len(cas)} descriptions, bon réglage en 1er {np.mean(rangs == 0):.0%}, "
            f"dans les 5 premiers {np.mean(rangs < 5):.0%}")


def apprendre(db) -> list[str]:
    collecte.relever(db)
    return [collecte.resume(db), pratiquer(db), mesurer(db)]


if __name__ == "__main__":
    if "--essayer" in sys.argv:
        for resultat in _essayer(json.load(sys.stdin)):
            print(json.dumps(resultat))
    else:
        db = base.ouvrir()
        match sys.argv[1:]:
            case ["chercher", demande]:
                for r in chercher(db, demande):
                    print(*r, sep=" | ")
            case _:
                print("\n".join(apprendre(db)))
