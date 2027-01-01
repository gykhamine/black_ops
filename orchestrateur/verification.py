"""Vérification par exécution : le candidat tourne dans le bac à sable, sur des fichiers factices.

Verdicts : « verifie » (exécuté et état attendu obtenu), « echec », « non_verifiable ».
Le disque réel n'est jamais touché. Sans isolation disponible, rien n'est exécuté.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess

from collecte import bac_a_sable

from .experts import Candidat

DELAI = 30


def _interne(chemin: str) -> str:
    """Un chemin absolu est rejoué sous le dossier de travail du bac."""
    if chemin.startswith("~"):
        raise ValueError("chemin_personnel")
    if os.path.isabs(chemin):
        return os.path.normpath("_racine" + os.path.normpath(chemin))
    return chemin


class _Deplacer(ast.NodeTransformer):
    def __init__(self, table: dict[str, str]):
        self.table = table

    def visit_Constant(self, noeud):
        if isinstance(noeud.value, str) and noeud.value in self.table:
            return ast.copy_location(ast.Constant(self.table[noeud.value]), noeud)
        return noeud


def preparer_essai(candidat: Candidat) -> dict:
    table = {c: _interne(c) for c in candidat.chemins if os.path.isabs(c) or c.startswith("~")}
    code = ast.unparse(_Deplacer(table).visit(ast.parse(candidat.code))) if table else candidat.code
    return {"code": code,
            "preparation": [[genre, _interne(c)] for genre, c in candidat.preparation],
            "attendus": [[_interne(c), etat] for c, etat in candidat.attendus]}


def verifier(candidat: Candidat) -> tuple[str, str]:
    """(verdict, motif)."""
    if candidat.sans_preuve or candidat.langage != "python":
        return "non_verifiable", candidat.sans_preuve or "langage_non_essaye"
    try:
        essai = preparer_essai(candidat)
    except (ValueError, SyntaxError) as e:
        return "non_verifiable", str(e)
    try:
        code, sortie, erreur = bac_a_sable.lancer(json.dumps(essai), DELAI, script="essai_code.py")
    except bac_a_sable.BacIndisponible:
        return "non_verifiable", "bac_indisponible"
    except subprocess.TimeoutExpired:
        return "echec", "delai_depasse"
    if bac_a_sable.MARQUE not in sortie:
        return "non_verifiable", f"echec_du_bac : code {code} : {erreur[-300:]}"
    r = json.loads(sortie.rsplit(bac_a_sable.MARQUE, 1)[1])
    if r.get("preparation_ratee"):
        return "non_verifiable", f"preparation_impossible : {r['preparation_ratee']}"
    if r["module_absent"]:
        return "non_verifiable", f"module_absent_du_bac : {r['module_absent']}"
    if r["reussi"]:
        return "verifie", ""
    return "echec", r["erreur"] or "etat_inattendu : " + ", ".join(f"{c} devrait être {v}" for c, v in r["ecarts"])
