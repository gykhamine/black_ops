"""Catalogue des fonctions et classes reprises de Serena, lu par AST (aucun import).

python3 -m introspection.serena.capacites [dossier_source ...]
Sans argument : blackops-lib.
"""
from __future__ import annotations

import ast
import inspect
import warnings
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
IGNORES = {".git", "__pycache__", ".venv", "venv", "node_modules"}


def signature(noeud, methode: bool = False) -> inspect.Signature:
    """Signature reconstruite depuis l'AST ; 'methode' retire self/cls."""
    a, P = noeud.args, inspect.Parameter
    positionnels = a.posonlyargs + a.args
    premier_defaut = len(positionnels) - len(a.defaults)
    params = []
    for i, arg in enumerate(positionnels):
        genre = P.POSITIONAL_ONLY if i < len(a.posonlyargs) else P.POSITIONAL_OR_KEYWORD
        params.append(P(arg.arg, genre, default=None if i >= premier_defaut else P.empty))
    if a.vararg:
        params.append(P(a.vararg.arg, P.VAR_POSITIONAL))
    for arg, defaut in zip(a.kwonlyargs, a.kw_defaults):
        params.append(P(arg.arg, P.KEYWORD_ONLY, default=P.empty if defaut is None else None))
    if a.kwarg:
        params.append(P(a.kwarg.arg, P.VAR_KEYWORD))
    statique = any(getattr(d, "id", "") == "staticmethod" for d in noeud.decorator_list)
    if methode and not statique and params:
        params = params[1:]
    return inspect.Signature(params)


def _fiche(noeud, chemin: str, nom: str, genre: str, sig) -> dict:
    doc = (ast.get_docstring(noeud) or "").strip().splitlines()
    module = chemin[:-3].replace("/", ".")
    return {
        "id": f"serena:{module}.{nom}", "type": genre, "domaine": "serena",
        "source": chemin, "ligne": noeud.lineno, "nom": nom,
        "params": [{"nom": p.name, "genre": p.kind.name, "requis": p.default is p.empty
                    and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)}
                   for p in sig.parameters.values()] if sig else [],
        "resume": doc[0] if doc else "",
    }


def extraire(dossier: Path) -> tuple[list[tuple[dict, inspect.Signature | None]], list[str]]:
    """Rend (fiches publiques avec signature, fichiers illisibles)."""
    fonctions = (ast.FunctionDef, ast.AsyncFunctionDef)
    resultat, illisibles = [], []
    for fichier in sorted(dossier.rglob("*.py")):
        relatif = fichier.relative_to(dossier)
        if IGNORES & set(relatif.parts):
            continue
        chemin = relatif.as_posix()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                arbre = ast.parse(fichier.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            illisibles.append(chemin)
            continue
        for n in arbre.body:
            if isinstance(n, (*fonctions, ast.ClassDef)) and n.name.startswith("_"):
                continue
            if isinstance(n, fonctions):
                sig = signature(n)
                resultat.append((_fiche(n, chemin, n.name, "fonction", sig), sig))
            elif isinstance(n, ast.ClassDef):
                resultat.append((_fiche(n, chemin, n.name, "classe", None), None))
                for m in n.body:
                    if isinstance(m, fonctions) and not m.name.startswith("_"):
                        sig = signature(m, methode=True)
                        fiche = _fiche(m, chemin, f"{n.name}.{m.name}", "methode", sig)
                        resultat.append((fiche, sig))
    return resultat, illisibles
