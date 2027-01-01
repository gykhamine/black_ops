"""Mémoire des épisodes de la boucle : ce qui a été proposé, ce que cela a donné, ce qu'une personne en a dit.

Deux lignes possibles dans donnees/memoire.jsonl (secrets masqués, privé) :
  proposition : {id, client, cle, entree, demande, source, exacte, t}
  avis        : {id, issue, erreur}   issue : reussi / echec (exécution) ; juste / faux (personne)
Une exécution réussie ne prouve pas que la réponse est la bonne : seul « juste » sert à apprendre.
"""
from __future__ import annotations

import json
import os
import time
import uuid

from collecte import base

from .masquage import masquer_secrets


def _ecrire(ligne: dict) -> None:
    try:
        chemin = base.dossier_donnees() / "memoire.jsonl"
        with os.fdopen(os.open(chemin, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except OSError:
        return  # la mémoire ne doit jamais empêcher de répondre


def episodes() -> list[dict]:
    """Propositions dans l'ordre, chacune avec ses avis : `issue` (dernier avis) et `erreur`."""
    try:
        texte = (base.dossier_donnees() / "memoire.jsonl").read_text(encoding="utf-8")
    except OSError:
        return []
    par_id = {}
    for brut in texte.splitlines():
        try:
            x = json.loads(brut)
        except ValueError:
            continue  # ligne coupée
        if "source" in x:
            par_id[x["id"]] = x | {"issue": None, "erreur": ""}
        elif x.get("id") in par_id:
            # Un jugement de personne n'est pas effacé par une exécution ultérieure.
            if par_id[x["id"]]["issue"] not in ("juste", "faux") or x["issue"] in ("juste", "faux"):
                par_id[x["id"]] |= {"issue": x["issue"], "erreur": x.get("erreur", "")}
    return list(par_id.values())


def proposer(client: str, cle: str, entree: str, demande: str, source: str, exacte: bool) -> str:
    identifiant = uuid.uuid4().hex[:8]
    _ecrire({"id": identifiant, "client": client, "cle": cle, "entree": entree,
             "demande": masquer_secrets(demande)[:500], "source": source, "exacte": exacte, "t": int(time.time())})
    return identifiant


def juger(identifiant: str, issue: str, erreur: str = "") -> None:
    _ecrire({"id": identifiant, "issue": issue, "erreur": masquer_secrets(erreur)[-2000:]})


def dernier(client: str, cle: str, entree: str) -> dict | None:
    return next((e for e in reversed(episodes())
                 if (e["client"], e["cle"], e["entree"]) == (client, cle, entree)), None)
