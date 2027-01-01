"""Réponses JSON pour l'agent (classification d'intention, filtre de table), sans modèle de code.

L'agent exécute ce qu'il reçoit : au moindre doute la réponse est la réponse « aucune » que son
prompt prévoit ({"action": null}, {"table": null}), et il suit son traitement habituel.
"""
from __future__ import annotations

import json
import re

from .langage import normaliser

_OPERATION = re.compile(r'^- "([^"]+)" \((?:paramètres|parameters) ?: [^)]*\) ?: (.*)$', re.M)
_TABLE = re.compile(r'^- table "([^"]+)" \(([^)]*)\) — (?:colonnes|columns) ?: (.*)$', re.M)
_CHAMP = re.compile(r"([\w-]+) \([^)]*\)")
_CITE = re.compile(r"'([^']+)'(?!\w)|\"([^\"]+)\"|«\s*([^»]+?)\s*»")
_DOUTE = re.compile(r"\?|\bne\b|\bn'|\bpas\b|\bsauf\b|\bou\b|\bnot\b|\bor\b|don't", re.I)
_OPERATEURS = {">=": r">=|au moins|at least", "<=": r"<=|au plus|at most",
               "!=": r"!=|different de|différent de|different from",
               ">": r">|sup[ée]rieure?s? [àa]|plus de|greater than|more than",
               "<": r"<|inf[ée]rieure?s? [àa]|moins de|less than",
               "=": r"=|[ée]gale?s? [àa]|equals?"}
_COMPARAISON = re.compile("|".join(_OPERATEURS.values()), re.I)
_VALEUR = r"\s*(?:à |a |to )?(\"[^\"]+\"|'[^']+'|-?\d+(?:[ \u00a0]\d{3})*(?:[.,]\d+)?)"


def _racines(texte: str) -> set[str]:
    return {m[:4] for m in normaliser(texte.replace("_", " ")).split() if len(m) > 2}


def _intention(prompt: str, demande: str) -> dict:
    mots = _racines(demande)
    notes = [(len(r), nom, desc) for nom, desc in _OPERATION.findall(prompt)
             if (r := _racines(nom)) and r <= mots]
    meilleur = max((n[0] for n in notes), default=0)
    retenues = [n for n in notes if n[0] == meilleur]
    if len(retenues) != 1 or _DOUTE.search(demande):
        return {"action": None}
    _, nom, desc = retenues[0]
    reponse = {"action": nom, "parametres": {}}
    cite = _CITE.search(demande)
    if cite and re.search(r"vise un objet|targets an object", desc):
        reponse["cible"] = next(g for g in cite.groups() if g)
    return reponse


def _filtre(prompt: str, demande: str) -> dict:
    aucun = {"table": None}
    mots = _racines(demande)
    tables = [(slug, _CHAMP.findall(champs)) for slug, nom, champs in _TABLE.findall(prompt)
              if any((r := _racines(x)) and r <= mots for x in (slug, nom))]
    if len(tables) != 1 or _DOUTE.search(demande):
        return aucun
    slug, champs = tables[0]
    filtres = []
    for champ in champs:
        nom = r"[ _]".join(map(re.escape, re.split(r"[-_]", champ)))
        for operateur, formes in _OPERATEURS.items():
            m = re.search(rf"\b{nom}\b\s*(?:est |is )?(?:{formes}){_VALEUR}", demande, re.I)
            if m:
                valeur = m.group(1).strip("\"'").replace(" ", "").replace("\u00a0", "") \
                    if m.group(1)[0] not in "\"'" else m.group(1)[1:-1]
                filtres.append({"champ": champ, "operateur": operateur, "valeur": valeur})
                break
    # Une comparaison non comprise donnerait un filtre partiel, donc faux.
    if not filtres or len(filtres) != len(_COMPARAISON.findall(demande)):
        return aucun
    rapport = bool(re.search(r"\b(?:puis|et|then|and)\b.*\b(?:rapport|pdf|document|report)\b", demande, re.I))
    return {"table": slug, "filtres": filtres, "rapport": rapport}


def repondre_json(prompt: str, demande: str) -> str:
    if _OPERATION.search(prompt):
        reponse = _intention(prompt, demande)
    elif _TABLE.search(prompt):
        reponse = _filtre(prompt, demande)
    else:  # format inconnu : la réponse vide que le prompt propose, sinon un objet vide
        m = re.search(r'\{"(\w+)": null\}', prompt)
        reponse = {m.group(1): None} if m else {}
    return f"```json\n{json.dumps(reponse, ensure_ascii=False)}\n```"
