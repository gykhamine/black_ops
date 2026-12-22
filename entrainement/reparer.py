"""Black Ops s'entraîne seul à expliquer et réparer (README_APPRENTISSAGE.md).

    python3 -m entrainement.reparer [--activer]

Un tour : provoque des pannes sur les services d'exercice tant qu'il manque des épisodes, puis
réentraîne les deux modèles s'il y a du nouveau. La première version qui bat les règles est activée ;
remplacer une version active demande --activer (décision 27 du cahier).
"""
from __future__ import annotations

import sys

from collecte import base
from collecte.services import SystemdIndisponible
from exercices import episode, fautes, services

from . import actions, causes, juger

CIBLE = 200


def pratiquer(db) -> None:
    """Un tour complet : chaque service d'exercice, chaque faute."""
    for variante in services.VARIANTES:
        for faute in fautes.FAUTES:
            try:
                episode.derouler(db, variante, faute)
            except services.Interdit as e:
                print(f"{variante} {faute} : {e}")


def entrainer_modeles(db, activer: bool = False) -> list[str]:
    """Rien à faire si aucun épisode n'est nouveau depuis le dernier entraînement."""
    episodes = causes.lire(db)
    dossier = base.dossier_donnees() / "modeles"
    repere = dossier / "episodes_appris"
    deja = repere.read_text() if repere.exists() else ""
    if len(episodes) < causes.MINIMUM or (deja == str(len(episodes)) and not activer):
        return []
    lots = (("causes", "faute", "foret", causes.regles, episodes),
            ("actions", "reparation", "arbre", actions._regles,
             [actions._avec_cause(e, e["faute"]) for e in episodes]))
    textes = []
    for fichier, cible, modele, reference, lot in lots:
        premier = not (dossier / f"{fichier}_actif.gy").exists()
        r = causes.mesurer_et_construire(lot, cible, modele, reference, fichier, activer or premier)
        textes.append(f"{fichier} : {juger.texte(r)}")
    repere.write_text(str(len(episodes)))
    return textes


def un_tour(activer: bool = False, cible: int = CIBLE) -> list[str]:
    db = base.ouvrir()
    try:
        if len(causes.lire(db)) < cible:
            try:
                pratiquer(db)
            except (services.Interdit, SystemdIndisponible, FileNotFoundError) as e:
                print(f"pas d'exercices : {e}")
        return entrainer_modeles(db, activer)
    finally:
        db.close()


if __name__ == "__main__":
    print("\n".join(un_tour("--activer" in sys.argv)) or "rien de nouveau à apprendre")
