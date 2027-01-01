"""Scripts pour l'agent : uniquement du code existant et vérifié par exécution (socle/agentgy/cibles).

La demande doit désigner exactement une cible (son nom, ou « nom : description »). Sinon : refus.
"""
from __future__ import annotations

import ast
import json
import re
from functools import lru_cache
from pathlib import Path

from .chaine import Refus
from .langage import normaliser

DOSSIER = Path(__file__).resolve().parents[1] / "socle" / "agentgy" / "cibles"
_AMORCE = re.compile(r"^(?:(?:calcule|calculer|donne|donner|affiche|afficher|dessine|dessiner|trace|tracer) )?"
                     r"(?:moi )?(?:(?:le|la|les|l|un|une) )?")


def _cle(texte: str) -> str:
    return _AMORCE.sub("", normaliser(texte))


@lru_cache(maxsize=1)
def _index() -> dict[str, set[str]]:
    """clé -> codes. Deux codes pour une même clé : la demande est ambiguë."""
    index: dict[str, set[str]] = {}
    for fichier in sorted(DOSSIER.glob("*.jsonl")):
        for brut in fichier.read_text(encoding="utf-8").splitlines():
            if not brut.strip():
                continue
            x = json.loads(brut)
            if not (x.get("verifie") and x.get("demande") and x.get("cible")):
                continue
            for texte in (x["demande"], x["demande"].split(" : ")[0]):
                index.setdefault(_cle(texte), set()).add(x["cible"])
    return index


def _definit(code: str, fonction: str) -> bool:
    try:
        return any(isinstance(n, ast.FunctionDef) and n.name == fonction for n in ast.parse(code).body)
    except SyntaxError:
        return False


def trouver(demande: str, entree: str) -> str:
    """`entree` : la fonction que l'agent attend, par exemple « formule(cible) »."""
    fonction = entree.split("(")[0]
    codes = [c for c in _index().get(_cle(demande), ()) if _definit(c, fonction)]
    if len(codes) != 1:
        raise Refus("reference_ambigue" if codes else "demande_non_reconnue")
    return codes[0]
