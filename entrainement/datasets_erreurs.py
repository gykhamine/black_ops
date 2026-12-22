"""Datasets « suivre les erreurs », tirés d'exécutions réelles : python3 -m entrainement.datasets_erreurs"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

from .erreurs import evolution, ontologie_projet, suivre

SORTIE = Path(__file__).resolve().parents[1] / "socle" / "erreurs"
DOMAINES = ("factures", "stock", "journaux", "sauvegarde", "rapport", "capteurs")
DOMAINE_EVAL = "capteurs"  # jamais vu à l'entraînement
MAIN = "import service\n\n\ndef main():\n    print(service.traiter_{d}())\n\n\nmain()\n"
SERVICE = "import outils\n\n\ndef traiter_{d}():\n    return outils.lire_{d}()\n"

# nom : (imports, corps de outils.lire_<d>, exception attendue)
CAS = {
    "cle": ("", "donnees = {{'total': 1}}\nreturn donnees['{d}']", "KeyError"),
    "indice": ("", "lignes = []\nreturn lignes[0]", "IndexError"),
    "type": ("", "return '{d}' + 1", "TypeError"),
    "valeur": ("", "return int('{d}')", "ValueError"),
    "attribut": ("", "resultat = None\nreturn resultat.{d}", "AttributeError"),
    "nom": ("", "return total_{d}", "NameError"),
    "division": ("", "return 100 / len([])", "ZeroDivisionError"),
    "module": ("", "import module_{d}_absent\nreturn 1", "ModuleNotFoundError"),
    "fichier": ("", "with open('{d}.csv') as f:\n    return f.read()", "FileNotFoundError"),
    "dossier": ("import os\n", "os.mkdir('{d}')\nwith open('{d}') as f:\n    return f.read()", "IsADirectoryError"),
    "existe": ("import os\n", "os.mkdir('{d}')\nos.mkdir('{d}')", "FileExistsError"),
    "non_vide": ("import os\n", "os.makedirs('{d}/sous')\nos.rmdir('{d}')", "OSError"),
    "droits": ("import subprocess\n", "open('{d}.sh', 'w').close()\nreturn subprocess.run(['./{d}.sh'])", "PermissionError"),
    "commande": ("import subprocess\n", "return subprocess.run(['outil_{d}'], check=True)", "FileNotFoundError"),
    "retour": ("import subprocess\n", "return subprocess.run(['ls', '{d}_absent'], check=True)", "subprocess.CalledProcessError"),
    "delai": ("import subprocess\n", "return subprocess.run(['sleep', '2'], timeout=0.1)", "subprocess.TimeoutExpired"),
    "port": ("import socket\n", "a, b = socket.socket(), socket.socket()\na.bind(('127.0.0.1', 0))\na.listen()\n"
             "b.bind(a.getsockname())", "OSError"),
    "cause": ("", "try:\n    open('{d}.conf')\nexcept OSError as e:\n    raise RuntimeError('configuration {d} illisible') from e",
              "RuntimeError"),
    "pendant": ("", "try:\n    return {{}}['{d}']\nexcept KeyError:\n    return int('repli')", "ValueError"),
}
BON = "import os\n\n\ndef lire_{d}():\n    with open(os.environ['SOURCE_{D}']) as f:\n        return int(f.read())\n"


def outils(cas: str, d: str) -> str:
    imports, corps, _ = CAS[cas]
    corps = "\n".join("    " + l for l in corps.format(d=d).splitlines())
    return f"{imports}\n\ndef lire_{d}():\n{corps}\n"


def projet(d: str, code_outils: str) -> dict[str, str]:
    return {"main.py": MAIN.format(d=d), "service.py": SERVICE.format(d=d), "outils.py": code_outils}


def executer(code: dict, fichiers: dict | None = None, variables: dict | None = None) -> dict:
    """Lance main.py dans un dossier temporaire ; les chemins deviennent /projet et <python>."""
    fichiers, variables = fichiers or {}, variables or {}
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp).resolve()
        for nom, contenu in {**code, **fichiers}.items():
            (racine / nom).write_text(contenu, encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", ""), "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1", **variables}
        r = subprocess.run([sys.executable, "main.py"], cwd=racine, env=env, capture_output=True,
                           text=True, timeout=20)
    norm = lambda t: t.replace(str(racine), "/projet").replace(sys.base_prefix, "<python>")
    stderr = norm(r.stderr)
    return {"code": code, "env": {**{f"fichier:{k}": v for k, v in fichiers.items()},
                                  **{f"variable:{k}": v for k, v in variables.items()}},
            "retour": r.returncode, "stdout": norm(r.stdout), "stderr": stderr, "suivi": suivre(stderr)}


def parcours_travail(d: str) -> list[dict]:
    """Un même travail, pas à pas : on change tantôt le code, tantôt l'environnement."""
    D, src = d.upper(), f"{d}.txt"
    bon = projet(d, BON.format(d=d, D=D))
    faux = projet(d, BON.format(d=d, D=D).replace("int(f.read())", "int(f.lire())"))
    var = {f"SOURCE_{D}": src}
    return [
        executer(faux),                          # variable absente
        executer(faux, variables=var),           # environnement : fichier absent
        executer(faux, {src: "douze"}, var),     # environnement : le code fautif est atteint
        executer(bon, {src: "douze"}, var),      # code corrigé : donnée invalide
        executer(bon, {src: "12"}, var),         # environnement : réussite
        executer(bon, {src: "12"}, var),         # rien ne change
        executer(faux, {src: "12"}, var),        # code : régression
    ]


def generer() -> dict[str, list]:
    lots: dict[str, list] = {}
    env = f"python{platform.python_version()}-{platform.system().lower()}"

    def ajouter(famille, d, **champs):
        ex = hashlib.sha256(json.dumps([famille, d, champs], sort_keys=True).encode()).hexdigest()[:12]
        chemin = f"eval/{famille}" if d == DOMAINE_EVAL else famille
        lots.setdefault(chemin, []).append({"ex": ex, "famille": famille, "source": f"scenario:{d}",
                                            "origine": "execution", "env": env, "verifie": True, **champs})

    for d in DOMAINES:
        for cas, (_, _, attendue) in CAS.items():
            r = executer(projet(d, outils(cas, d)))
            if r["suivi"]["erreur"] != attendue:
                raise RuntimeError(f"{d}/{cas} : {attendue} attendue\n{r['stderr']}")
            famille = "systeme" if r["suivi"]["systeme"] else "traceback"
            ajouter(famille, d, tache="suivre", entree={"code": r["code"], "stderr": r["stderr"],
                    "retour": r["retour"]}, sortie=r["suivi"])
            ajouter("ontologie", d, tache="decrire_projet", entree={"code": r["code"]},
                    sortie=ontologie_projet(r["code"]))
        pas = parcours_travail(d)
        vue = lambda r: {"code": r["code"], "env": r["env"], "stderr": r["stderr"]}
        for i, (a, b) in enumerate(zip(pas, pas[1:]), 1):
            ajouter("evolution", d, tache="evolution_travail", travail=f"lecture_{d}", etape=i,
                    entree={"avant": vue(a), "apres": vue(b)}, sortie=evolution(a, b))
    return lots


def verifier() -> tuple[int, int]:
    """Relit les jeux écrits : chaque sortie doit se recalculer à l'identique depuis son entrée."""
    total = erreurs = 0
    for f in sorted(SORTIE.rglob("*.jsonl")):
        for ligne in f.read_text(encoding="utf-8").splitlines():
            x = json.loads(ligne)
            e = x["entree"]
            if x["tache"] == "suivre":
                calcule = suivre(e["stderr"])
            elif x["tache"] == "decrire_projet":
                calcule = ontologie_projet(e["code"])
            else:
                calcule = evolution(*({**e[k], "suivi": suivre(e[k]["stderr"])} for k in ("avant", "apres")))
            total += 1
            erreurs += calcule != x["sortie"]
    return total, erreurs


def main() -> None:
    lots = generer()
    for nom, lignes in sorted(lots.items()):
        chemin = SORTIE / f"{nom}.jsonl"
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes), encoding="utf-8")
        print(f"{nom} : {len(lignes)}")
    print("vérification (total, erreurs) :", verifier())


if __name__ == "__main__":
    main()
