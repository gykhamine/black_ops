"""Blocs du code de l'agent : python3 -m entrainement.datasets_blocs_agent /chemin/agentgy

Chaque fonction ou classe de premier niveau devient une cible ; la demande est sa docstring,
à défaut son nom. Ces blocs ne sont pas exécutés (verifie = False) : beaucoup demandent Django.
"""
from __future__ import annotations

import ast
import re
import sys
import warnings
from pathlib import Path

from entrainement.datasets_serena import ecrire, est_eval, ligne
from introspection.serena.capacites import RACINE

DOSSIER = RACINE / "socle" / "agentgy" / "blocs"
DOMAINES = (("ontologie", "ontolog"), ("statistiques", "statisti|series_"), ("formules", "formule|calcul"),
            ("graphiques", "graphique|visuali"), ("documents", "document|pdf|report|entete|synthese"),
            ("modeles", "^IA/|modele|reseau|entrain|inference"), ("taches", "tache|task|declencheur|agenda|agent"),
            ("siem", "siem"), ("geo", "geo|flux|vision|logistique"), ("finances", "financ|wallet|compta|montant"))
SECRET = re.compile(r"(?i)\b(password|secret|token|api_key)\b\s*=\s*[\"'][^\"']{8,}[\"']")


def domaine(chemin: str) -> str:
    return next((d for d, motif in DOMAINES if re.search(motif, chemin)), "autres")


def construire(source: Path):
    lignes, vus = {}, set()
    for fichier in sorted([*source.glob("engine/**/*.py"), *source.glob("IA/**/*.py")]):
        chemin = fichier.relative_to(source).as_posix()
        if re.search(r"migrations|/tests?[_/]", chemin):
            continue
        texte = fichier.read_text(encoding="utf-8")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                arbre = ast.parse(texte)
        except SyntaxError:
            continue
        for n in arbre.body:
            if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            code = ast.get_source_segment(texte, n)
            if code in vus or SECRET.search(code):
                continue
            vus.add(code)
            doc = (ast.get_docstring(n) or "").strip().split("\n\n")[0]
            demande = " ".join(doc.split()) or n.name.strip("_").replace("_", " ")
            lignes.setdefault(domaine(chemin), []).append(
                ligne("agentgy_blocs", f"{chemin}:{n.name}", "source", demande=demande, cible=code,
                      origine_demande="docstring" if doc else "nom") | {"verifie": False})
    for nom, groupe in sorted(lignes.items()):
        ecrire(DOSSIER / f"{nom}.jsonl", [l for l in groupe if not est_eval(l["source"])])
        ecrire(DOSSIER / "eval" / f"{nom}.jsonl", [l for l in groupe if est_eval(l["source"])])
    print("total :", sum(map(len, lignes.values())))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage : python3 -m entrainement.datasets_blocs_agent /chemin/agentgy")
    construire(Path(sys.argv[1]).resolve())
