"""Demande en français -> appel Python vérifié (il n'est pas exécuté ici)."""
from __future__ import annotations

import importlib
import inspect
import json
import re
import unicodedata
import zlib

import numpy as np

from collecte import base, scenarios
from securite.audit_code import auditer_blanc

from .verificateur import verifier_syntaxe

SEUIL = 0.7  # probabilité minimale pour répondre
_VALEUR = re.compile(r"'([^']+)'|\"([^\"]+)\"|«\s*([^»]+?)\s*»|((?:~|\.{0,2}/)[^\s,;]+|[\w-]+(?:\.[\w-]+)*\.\w+)")


class Refus(Exception):
    pass


def extraire(demande: str) -> tuple[str, list[str]]:
    """(texte sans les valeurs, valeurs dans l'ordre d'apparition)."""
    valeurs = []

    def remplacer(m):
        valeurs.append(next(g for g in m.groups() if g is not None))
        return " V "

    return _VALEUR.sub(remplacer, demande), valeurs


def vecteur(demande: str, taille: int = 512) -> np.ndarray:
    texte, _ = extraire(demande)
    texte = unicodedata.normalize("NFKD", texte.lower()).encode("ascii", "ignore").decode()
    texte = f" {' '.join(re.findall(r'[a-z0-9]+', texte))} "
    v = np.zeros(taille)
    for n in (3, 4, 5):
        for i in range(len(texte) - n + 1):
            v[zlib.crc32(texte[i:i + n].encode()) % taille] += 1
    norme = np.linalg.norm(v)
    return v / norme if norme else v


def choisir_action(demande: str) -> tuple[str, float]:
    chemin = base.dossier_donnees() / "modeles" / "demande_actif.gy"
    if not chemin.exists():
        raise Refus("modele_indisponible")
    from entrainement.modeles_systeme import bibliotheque
    clf, _, _ = bibliotheque()._gy_to_sklearn(str(chemin))
    classes = json.loads(chemin.with_name(chemin.name + ".classes.json").read_text(encoding="utf-8"))
    p = clf.predict_proba(vecteur(demande)[None, :])[0]
    i = int(np.argmax(p))
    return classes[int(clf.classes_[i])], float(p[i])


def ecrire_code(action_id: str, valeurs: list[str]) -> str:
    """Les valeurs remplissent les paramètres requis, dans l'ordre."""
    module, _, nom = action_id[3:].partition(".")
    fonction = getattr(importlib.import_module(module), nom)
    requis = [p for p in scenarios.ACTIONS[module][nom]["params"]
              if p in inspect.signature(fonction).parameters]
    if len(valeurs) != len(requis):
        raise Refus("parametres_invalides")
    appel = f"{module}.{nom}({', '.join(map(repr, valeurs))})"
    if nom in ("which", "disk_usage", "listdir"):  # lecture : montrer le résultat
        appel = f"print({appel})"
    code = f"import {module}\n{appel}\n"
    if verifier_syntaxe(code) or auditer_blanc(code, {module}):
        raise Refus("code_rejete")
    return code


def traiter_naturel(demande: str, client: str = "serena") -> str:
    action_id, probabilite = choisir_action(demande)
    if action_id == "hors_liste" or probabilite < SEUIL:
        raise Refus("demande_non_reconnue")
    # agentgy exécute la réponse : pas de suppression ni de déplacement sur une phrase.
    if client != "serena" and "supprime" in scenarios.effets(action_id):
        raise Refus("action_interdite")
    return ecrire_code(action_id, extraire(demande)[1])
