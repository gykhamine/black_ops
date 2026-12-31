"""Demandes refusées -> exemples étiquetés -> réentraînement.

    python3 -m entrainement.apprendre_demandes lister
    python3 -m entrainement.apprendre_demandes etiqueter ID ACTION    # ou hors_liste
    python3 -m entrainement.apprendre_demandes ignorer ID
    python3 -m entrainement.apprendre_demandes actions
    python3 -m entrainement.apprendre_demandes entrainer [--activer]
    python3 -m entrainement.apprendre_demandes retour                 # version précédente

La file se remplit seule. L'étiquette vient d'une personne : un modèle qui
s'étiquette lui-même apprend ses propres erreurs.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

from collecte import base
from collecte.demandes import EVALUATION
from moteur.masquage import masquer_secrets
from moteur.systeme import _VALEUR, etapes, servibles

from . import modele_demande

MOTIFS = ("demande_non_reconnue", "modele_indisponible")
CANAUX = ("terminal", "agent", "autre")


def gabarit(phrase: str) -> str:
    """Valeurs remplacées par X, Y… ; secrets masqués."""
    noms = iter("XYZUVW")
    return " ".join(masquer_secrets(_VALEUR.sub(lambda m: next(noms, "W"), phrase)).split())


def _cle(phrase: str) -> str:
    return hashlib.sha256(phrase.lower().strip(" .?!").encode()).hexdigest()[:8]


def _ajouter(nom: str, ligne: dict) -> None:
    chemin = base.dossier_donnees() / nom
    with os.fdopen(os.open(chemin, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + "\n")


def _lire(nom: str) -> list[dict]:
    try:
        texte = (base.dossier_donnees() / nom).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    lignes = []
    for x in texte.splitlines():
        try:
            lignes.append(json.loads(x))
        except ValueError:
            pass  # ligne coupée
    return lignes


def a_etiqueter() -> dict[str, dict]:
    """id -> {phrase, fois}. Une phrase à plusieurs étapes est proposée étape par étape."""
    vues = {_cle(e["phrase"]) for e in modele_demande.exemples()}
    vues |= {x["id"] for x in _lire("demandes_ignorees.jsonl")}
    vues |= {_cle(p) for liste in EVALUATION.values() for p in liste}  # le test figé reste inédit
    file: dict[str, dict] = {}
    for n in _lire("non_servies.jsonl"):
        if n.get("motif") not in MOTIFS or n.get("canal") not in CANAUX:
            continue
        for morceau in etapes(n.get("demande", "")):
            if len(morceau) > 200 or "\n" in morceau:
                continue  # pas une demande d'une seule action
            phrase = gabarit(morceau)
            if _cle(phrase) not in vues:
                file.setdefault(_cle(phrase), {"phrase": phrase, "fois": 0})["fois"] += 1
    return file


def etiqueter(identifiant: str, action: str) -> str:
    """Retourne « train » ou « test » : une phrase sur trois de chaque action sert au test."""
    if action != "hors_liste" and action not in servibles():
        raise ValueError(f"action inconnue ou non servie : {action}")
    file = a_etiqueter()
    if identifiant not in file:
        raise ValueError(f"identifiant inconnu : {identifiant}")
    deja = sum(e["action"] == action for e in modele_demande.exemples())
    jeu = "test" if deja % 3 == 2 else "train"
    _ajouter("exemples_demandes.jsonl", {"phrase": file[identifiant]["phrase"], "action": action, "jeu": jeu})
    return jeu


def retour() -> None:
    dossier = base.dossier_donnees() / "modeles"
    precedent = dossier / "demande_precedent.gy"
    if not precedent.exists():
        raise ValueError("aucune version précédente")
    precedent.replace(dossier / "demande_actif.gy")
    (dossier / "demande_precedent.gy.classes.json").replace(dossier / "demande_actif.gy.classes.json")


def main(args: list[str]) -> int:
    commande = args[0] if args else "lister"
    try:
        if commande == "lister":
            for i, x in sorted(a_etiqueter().items(), key=lambda v: -v[1]["fois"]):
                print(f"{i}  x{x['fois']}  {x['phrase']}")
        elif commande == "actions":
            print("\n".join(sorted(servibles()) + ["hors_liste"]))
        elif commande == "etiqueter":
            print(etiqueter(args[1], args[2]))
        elif commande == "ignorer":
            _ajouter("demandes_ignorees.jsonl", {"id": args[1]})
        elif commande == "entrainer":
            print(json.dumps(modele_demande.construire("--activer" in args), ensure_ascii=False, indent=1))
        elif commande == "retour":
            retour()
        else:
            print(__doc__)
            return 1
    except (ValueError, IndexError) as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
