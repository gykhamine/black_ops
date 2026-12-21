"""Audit du code produit (section 7, 26.2, liste blanche)."""
from __future__ import annotations

import ast

NOMS_INTERDITS = {
    "eval", "exec", "compile", "__import__", "open", "input",
    "globals", "getattr", "setattr", "__builtins__",
}
ATTRIBUTS_INTERDITS = {
    "system", "popen", "read_pickle", "__globals__", "__subclasses__",
}


def auditer_blanc(source: str, modules_permis: set[str], noms_permis: tuple = ()) -> list[tuple]:
    """Retourne la liste des failles (ligne, type, nom)."""
    interdits = NOMS_INTERDITS - set(noms_permis)
    failles = []
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.Import):
            noms = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            noms = [n.module or "."]
            failles += [
                (n.lineno, "nom_interdit", a.name)
                for a in n.names
                if a.name == "*" or a.name in ATTRIBUTS_INTERDITS
            ]
        else:
            noms = []
        failles += [
            (n.lineno, "import_hors_liste", m)
            for m in noms
            if m.split(".")[0] not in modules_permis
        ]
        if isinstance(n, ast.Name) and n.id in interdits:
            failles.append((n.lineno, "nom_interdit", n.id))
        if isinstance(n, ast.Attribute) and n.attr in ATTRIBUTS_INTERDITS:
            failles.append((n.lineno, "attribut_interdit", n.attr))
    return failles
