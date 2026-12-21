"""Écriture, lecture, validation des indices bo.* (section 25.4)."""
from __future__ import annotations

import ast
import tokenize
from io import StringIO


CHAMPS = ("piece", "competence", "recoit", "rend", "effets", "depend", "attributs", "vie")


def lire_indices(source: str) -> dict:
    """Extrait les champs bo.* de la docstring et des commentaires `# bo:...`."""
    indices: dict = {}
    arbre = ast.parse(source)
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            doc = ast.get_docstring(noeud) or ""
            for ligne in doc.splitlines():
                ligne = ligne.strip()
                if ligne.startswith("bo.") and ":" in ligne:
                    cle, val = ligne[3:].split(":", 1)
                    indices[cle.strip()] = val.strip()
    return indices


def ecrire_indices(plan: dict) -> str:
    """Produit le bloc de docstring bo.* (déterministe)."""
    lignes = ["", "    bo.piece: " + str(plan.get("id", ""))]
    for cle in CHAMPS:
        if cle in plan:
            lignes.append(f"    bo.{cle}: {plan[cle]}")
    return "\n".join(lignes) + "\n"


def valider_indices(source: str, attendu: dict) -> list[str]:
    """Retourne la liste des incohérences (vide si OK)."""
    lus = lire_indices(source)
    erreurs = []
    for cle, val in attendu.items():
        if lus.get(cle) != str(val):
            erreurs.append(f"indice {cle} : lu={lus.get(cle)!r} attendu={val!r}")
    return erreurs
