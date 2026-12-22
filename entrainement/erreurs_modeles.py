"""Entraîne deux modèles sur les erreurs d'exécution : python3 -m entrainement.erreurs_modeles

point : dans un stderr, quelle ligne « File » est à corriger (sans comparer le chemin à /projet/ par une règle).
issue : à partir du code seul, quelle exception sera levée.
Essai « inédit » : des formes de code absentes de l'entraînement, réellement exécutées.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np

from collecte import base

from . import datasets_erreurs as d
from .erreurs import lire_traceback
from .modeles_systeme import MODELES, bibliotheque, entrainer


def lire(eval_: bool) -> list[dict]:
    dossier = d.SORTIE / "eval" if eval_ else d.SORTIE
    puce = d.SORTIE.parent / "esp32" / ("eval" if eval_ else "")
    fichiers = [dossier / "traceback.jsonl", dossier / "systeme.jsonl", puce / "serie.jsonl", puce / "reseau.jsonl"]
    exemples = [json.loads(l) for f in fichiers for l in f.read_text(encoding="utf-8").splitlines()]
    return [x for x in exemples if x["sortie"]["erreur"]]  # les réussites n'ont rien à corriger


# --- formes inédites : (imports, corps de outils.lire_<d>, exception) ---
INEDITS = [
    ("import json\n", "return json.loads('{d}')", "json.decoder.JSONDecodeError"),
    ("", "def interne():\n    return {{}}['{d}']\nreturn interne()", "KeyError"),
    ("", "class Lecteur:\n    def lire(self):\n        return [][3]\nreturn Lecteur().lire()", "IndexError"),
    ("", "for valeur in ['1', '{d}']:\n    total = int(valeur)\nreturn total", "ValueError"),
    ("", "def a(x):\n    return b(x)\ndef b(x):\n    return x / 0\nreturn a(1)", "ZeroDivisionError"),
    ("from pathlib import Path\n", "return Path('{d}.ini').read_text()", "FileNotFoundError"),
    ("import shutil\n", "return shutil.copy('{d}.src', '{d}.dst')", "FileNotFoundError"),
    ("", "noms = None\nreturn [n for n in noms]", "TypeError"),
    ("import os\n", "return os.environ['{d}_ABSENTE']", "KeyError"),
    ("import subprocess\n", "return subprocess.check_output(['cat', '{d}.log'])", "subprocess.CalledProcessError"),
]


def inedits() -> list[dict]:
    sorties = []
    for dom in d.DOMAINES:
        for imports, corps, attendue in INEDITS:
            texte = "\n".join("    " + l for l in corps.format(d=dom).splitlines())
            r = d.executer(d.projet(dom, f"{imports}\n\ndef lire_{dom}():\n{texte}\n"))
            if r["suivi"]["erreur"] != attendue:
                raise RuntimeError(f"{attendue} attendue\n{r['stderr']}")
            sorties.append({"entree": {"code": r["code"], "stderr": r["stderr"]}, "sortie": r["suivi"]})
    return sorties


# --- modèle « point » : une ligne de matrice par cadre ---
def cadres(stderr: str):
    blocs = lire_traceback(stderr)
    tous = [(i, j, c) for i, b in enumerate(blocs) for j, c in enumerate(b["cadres"])]
    X = []
    for k, (i, j, c) in enumerate(tous):
        f = c["fichier"]
        X.append([i, len(blocs), j, len(blocs[i]["cadres"]) - 1 - j, k, len(tous) - 1 - k,
                  f.startswith("/"), f.startswith("<"), f.count("/"), "lib" in f, "python" in f,
                  c["fonction"] == "<module>", len(c["code"])])
    return np.array(X, dtype=float), [c for _, _, c in tous]


def mesurer_point(predire, exemples) -> float:
    bons = 0
    for x in exemples:
        X, liste = cadres(x["entree"]["stderr"])
        bons += liste[int(np.argmax(predire(X)))] == x["sortie"]["a_corriger"]
    return bons / len(exemples)


def dernier_cadre(exemples) -> float:
    """Référence naïve : la dernière ligne « File » affichée."""
    return sum(cadres(x["entree"]["stderr"])[1][-1] == x["sortie"]["a_corriger"] for x in exemples) / len(exemples)


# --- modèle « issue » : traits tirés de l'arbre syntaxique de outils.py ---
def traits(code: dict) -> set[str]:
    sorties = set()
    for n in ast.walk(ast.parse(code["outils.py"])):
        nom = type(n).__name__
        sorties.add(nom)
        if isinstance(n, ast.Call):
            cible = ast.unparse(n.func)
            sorties.add("appel=" + cible)
        elif isinstance(n, ast.Constant):
            sorties.add("constante=" + type(n.value).__name__)
        elif isinstance(n, (ast.Subscript, ast.BinOp)):
            sorties.add(f"{nom}={type(getattr(n, 'op', getattr(n, 'value', None))).__name__}")
    return sorties


def matrice(exemples, mots) -> np.ndarray:
    return np.array([[float(m in traits(x["entree"]["code"])) for m in mots] for x in exemples])


def construire() -> dict:
    bibliotheque()
    dossier = base.dossier_donnees() / "modeles"
    dossier.mkdir(parents=True, exist_ok=True)
    appris, reserve, neufs = lire(False), lire(True), inedits()

    mats = [cadres(x["entree"]["stderr"]) for x in appris]
    X = np.vstack([m[0] for m in mats])
    y = np.array([int(c == x["sortie"]["a_corriger"]) for x, m in zip(appris, mats) for c in m[1]])
    mots = sorted(set().union(*(traits(x["entree"]["code"]) for x in appris)))
    classes = sorted({x["sortie"]["erreur"] for x in appris})
    Xi = matrice(appris, mots)
    yi = np.array([classes.index(x["sortie"]["erreur"]) for x in appris])
    majorite = classes[np.bincount(yi).argmax()]

    rapport = {"exemples": {"appris": len(appris), "reserve": len(reserve), "inedits": len(neufs)},
               "point": {"reference_dernier_cadre": {"reserve": dernier_cadre(reserve), "inedits": dernier_cadre(neufs)}},
               "issue": {"reference_majorite": {n: float(np.mean([x["sortie"]["erreur"] == majorite for x in j]))
                                                for n, j in (("reserve", reserve), ("inedits", neufs))}}}
    for nom in MODELES:
        chemin = dossier / f"erreurs_point_{nom}.gy"
        entrainer(nom, X, y, chemin)
        clf, _, _ = bibliotheque()._gy_to_sklearn(str(chemin))
        proba = lambda m, clf=clf: clf.predict_proba(m)[:, list(clf.classes_).index(1)]
        rapport["point"][nom] = {"reserve": mesurer_point(proba, reserve), "inedits": mesurer_point(proba, neufs)}

        chemin = dossier / f"erreurs_issue_{nom}.gy"
        predire = entrainer(nom, Xi, yi, chemin)
        Path(f"{chemin}.json").write_text(json.dumps({"mots": mots, "classes": classes}), encoding="utf-8")
        rapport["issue"][nom] = {
            n: float(np.mean([classes[int(p)] == x["sortie"]["erreur"] for p, x in zip(predire(matrice(j, mots)), j)]))
            for n, j in (("reserve", reserve), ("inedits", neufs))}
    (base.dossier_donnees() / "rapport_erreurs.json").write_text(json.dumps(rapport, indent=1), encoding="utf-8")
    return rapport


if __name__ == "__main__":
    print(json.dumps(construire(), indent=1))
