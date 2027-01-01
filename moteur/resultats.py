"""Garde ce que Serena ou agentgy renvoie après un appel : la source d'exemples tirés de l'usage.

Rien de ce qui est noté ici ne sert à l'entraînement sans validation (entrainement/usage.py).
"""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timezone

from collecte import base

from .masquage import masquer_secrets

_CODE = re.compile(r"""(?i)\b(?:code de retour|code retour|exit code|exit status|return ?code)["']?\s*[:=]?\s*(-?\d+)\b""")
_PLANTAGE = re.compile(r"(?m)^(?:Traceback \(most recent call last\)|(?:bash|sh): .*(?:command not found|commande introuvable))")


def _texte(m: dict) -> str:
    c = m.get("content")
    if isinstance(c, list):
        c = "".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c if isinstance(c, str) else ""


def issue(rendu: str) -> str:
    """« reussi » seulement sur un code de retour explicite ; dans le doute, « inconnu »."""
    lignes = [l for l in rendu.splitlines() if l.strip()]
    for ligne in lignes[-1:] + lignes[:1]:  # ailleurs, ce serait le contenu d'un journal
        if m := _CODE.search(ligne):
            return "reussi" if int(m.group(1)) == 0 else "echec"
    return "echec" if _PLANTAGE.search(rendu) else "inconnu"


def noter(messages: list[dict], client: str, extraire_demande) -> None:
    """Une ligne par résultat, reliée à son appel par tool_call_id."""
    try:
        debut = len(messages)
        while debut and messages[debut - 1].get("role") == "tool":
            debut -= 1
        i = max(i for i, m in enumerate(messages[:debut]) if m.get("tool_calls"))
        demande = next(_texte(m) for m in reversed(messages[:i]) if m.get("role") == "user")
        appels = {a.get("id"): a for a in messages[i]["tool_calls"]}
        rendus = messages[debut:]
        lignes = []
        for m in rendus:
            appel = appels.get(m.get("tool_call_id"))
            if appel is None and len(appels) == len(rendus) == 1 and not m.get("tool_call_id"):
                appel = next(iter(appels.values()))
            if appel is None:
                continue  # pas d'appariement sûr : on ne devine pas
            try:
                commande = json.loads(appel["function"]["arguments"]).get("command", "")
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            rendu = _texte(m)
            lignes.append({
                "id": uuid.uuid4().hex[:12], "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "env_hash": base.env_hash(), "appel_id": str(appel.get("id", "")), "client": client,
                "demande": masquer_secrets(extraire_demande(demande)), "commande": masquer_secrets(commande),
                "resultat": masquer_secrets(rendu)[:4000], "issue": issue(rendu),
                "de_blackops": str(appel.get("id", "")).startswith("bo")})
        if not lignes:
            return
        chemin = base.dossier_donnees() / "resultats.jsonl"
        with os.fdopen(os.open(chemin, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes))
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, StopIteration):
        return  # la note ne doit jamais changer la réponse
