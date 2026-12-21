"""Vérification du code produit : syntaxe, imports, contrat de vie, typage du plan."""
from __future__ import annotations

import ast
import py_compile
import tempfile
from pathlib import Path


def verifier_syntaxe(source: str) -> list[str]:
    erreurs = []
    try:
        ast.parse(source)
    except SyntaxError as e:
        erreurs.append(f"syntaxe : {e.msg} ligne {e.lineno}")
    return erreurs


def verifier_imports(source: str, modules_permis: set[str]) -> list[str]:
    erreurs = []
    arbre = ast.parse(source)
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] not in modules_permis:
                    erreurs.append(f"import hors liste : {a.name}")
        elif isinstance(n, ast.ImportFrom):
            if (n.module or "").split(".")[0] not in modules_permis:
                erreurs.append(f"import hors liste : {n.module}")
    return erreurs


def verifier_compile(source: str) -> list[str]:
    erreurs = []
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write(source)
        chemin = f.name
    try:
        py_compile.compile(chemin, doraise=True)
    except py_compile.PyCompileError as e:
        erreurs.append(str(e))
    finally:
        Path(chemin).unlink(missing_ok=True)
    return erreurs
