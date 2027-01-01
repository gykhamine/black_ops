"""Quand tout est construit : composer des enchaînements, prédire, exécuter, comparer.

Chaque tour tire de nouveaux enchaînements (compteur conservé) : il y a toujours quelque chose à tester.
Exécution dans un dossier temporaire neuf, avec des noms relatifs fixes écrits ici seulement.
Sorties : donnees/datasets/compositions.jsonl (accords), donnees/compositions_ecarts.jsonl (à corriger).
"""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from collecte import base
from moteur import composition, systeme

NOMS = ("a", "b", "c", "a/x", "b/y", "p.zip")
ACTIONS = {"py:os.mkdir": 1, "py:pathlib.Path.touch": 1, "py:os.remove": 1, "py:os.rmdir": 1,
           "py:shutil.rmtree": 1, "py:os.listdir": 1, "py:shutil.copy": 2, "py:shutil.copytree": 2,
           "py:shutil.move": 2, "py:os.rename": 2, "py:shutil.make_archive": 2, "py:shutil.unpack_archive": 2}


def _etat(racine: Path) -> dict[str, str]:
    return {p.relative_to(racine).as_posix(): "dossier" if p.is_dir() else "fichier" for p in racine.rglob("*")}


def essayer(graine: int, longueur: int = 4) -> dict:
    """Un enchaînement : l'étape prédite possible doit réussir et produire ce qui est prévu."""
    tirage = random.Random(graine)
    with tempfile.TemporaryDirectory() as d:
        racine = Path(d)
        (racine / "a").mkdir()
        (racine / "a" / "x").write_text("x")
        (racine / "b").write_text("b")
        disque = composition.Disque(lire_reel=False)
        for nom, genre in (("a", "dossier"), ("a/x", "fichier"), ("b", "fichier"), ("c", "absent"), ("p.zip", "absent")):
            disque.poser(nom, genre)
        etapes, ecarts = [], []
        for _ in range(longueur * 5):
            if len(etapes) == longueur:
                break
            action = tirage.choice(list(ACTIONS))
            valeurs = [tirage.choice(NOMS) for _ in range(ACTIONS[action])]
            avant = dict(disque.etat)
            try:
                code = systeme.ecrire_code(action, valeurs)
                composition.simuler(disque, action, systeme.parametres(action, valeurs))
            except systeme.Refus:
                disque.etat = avant
                continue
            r = subprocess.run([sys.executable, "-c", code], cwd=d, capture_output=True, text=True, timeout=20)
            etapes.append({"action": action, "valeurs": valeurs})
            reel = _etat(racine)
            faux = [c for c, g in disque.etat.items()
                    if (g == "absent" and c in reel) or (g == "dossier" and reel.get(c) != "dossier")
                    or (g in ("fichier", "zip") and reel.get(c) != "fichier")]
            if r.returncode or faux:
                ecarts = [r.stderr.strip().splitlines()[-1] if r.returncode else "etat:" + ",".join(faux)]
                break
    return {"graine": graine, "etapes": etapes, "ecarts": ecarts}


def un_tour(nombre: int = 25) -> dict:
    dossier = base.dossier_donnees()
    (dossier / "datasets").mkdir(parents=True, exist_ok=True)
    compteur = dossier / "compositions.compteur"
    debut = int(compteur.read_text()) if compteur.exists() else 0
    resultats = [essayer(g) for g in range(debut, debut + nombre)]
    for fichier, lignes in ((dossier / "datasets" / "compositions.jsonl", [r for r in resultats if not r["ecarts"]]),
                            (dossier / "compositions_ecarts.jsonl", [r for r in resultats if r["ecarts"]])):
        with fichier.open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes)
    compteur.write_text(str(debut + nombre))
    return {"essais": nombre, "ecarts": sum(bool(r["ecarts"]) for r in resultats), "total": debut + nombre}


if __name__ == "__main__":
    print(un_tour())
