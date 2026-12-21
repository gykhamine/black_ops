"""Fabrique le socle commun (section 25.3, étape 43)."""
from __future__ import annotations

import ast
import keyword
import py_compile
import tempfile
from pathlib import Path


def fiche_mot_cle(mot: str) -> dict:
    """Fiche d'un mot-clé Python (calculée par keyword, pas écrite à la main)."""
    if mot not in keyword.kwlist and mot not in keyword.softkwlist:
        return {"mot": mot, "connu": False}
    return {"mot": mot, "connu": True, "souple": mot in keyword.softkwlist}


def localiser_erreur(code: str) -> dict:
    """Localise l'erreur de syntaxe réelle de Python (ast.parse)."""
    try:
        ast.parse(code)
    except SyntaxError as e:
        return {"ligne": e.lineno, "colonne": e.offset, "nature": e.msg}
    return {"ligne": None, "colonne": None, "nature": None}


def code_compile(code: str) -> bool:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write(code)
        chemin = f.name
    try:
        py_compile.compile(chemin, doraise=True)
        return True
    except py_compile.PyCompileError:
        return False
    finally:
        Path(chemin).unlink(missing_ok=True)
