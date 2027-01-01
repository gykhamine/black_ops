"""Demande en français -> appel Python vérifié (il n'est pas exécuté ici)."""
from __future__ import annotations

import importlib
import inspect
import json
import re
import unicodedata
import zlib
from pathlib import Path

import numpy as np

from collecte import base, scenarios
from securite.audit_code import auditer_blanc

from . import langage
from .prevision import echec_prevu
from .verif_catalogue import absents
from .verificateur import verifier_syntaxe

SEUIL = 0.7  # probabilité minimale pour répondre
# Une apostrophe d'élision (« l'archive », « n'efface ») n'ouvre pas une valeur.
_VALEUR = re.compile(r"(?<!\w)'(.+?)'(?!\w)|\"([^\"]+)\"|«\s*([^»]+?)\s*»|((?:~|\.{0,2}/)[^\s,;]+|[\w-]+(?:\.[\w-]+)*\.\w+)")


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
    chemin, representer = base.dossier_donnees() / "modeles" / "langage_actif.gy", langage.vecteur
    if not chemin.exists():  # repli : le modèle français
        chemin, representer = chemin.with_name("demande_actif.gy"), vecteur
    if not chemin.exists():
        raise Refus("modele_indisponible")
    from entrainement.modeles_systeme import bibliotheque
    clf, _, _ = bibliotheque()._gy_to_sklearn(str(chemin))
    classes = json.loads(chemin.with_name(chemin.name + ".classes.json").read_text(encoding="utf-8"))
    p = clf.predict_proba(representer(extraire(demande)[0])[None, :])[0]
    i = int(np.argmax(p))
    return classes[int(clf.classes_[i])], float(p[i])


# Valeurs de test, sans usage pour une demande réelle : ces actions ne sont pas servies.
NON_SERVIES = {"py:pathlib.Path.write_text", "py:tempfile.TemporaryFile", "py:tempfile.mkstemp",
               "py:zipfile.ZipFile", "py:tarfile.open"}
_LECTURES = ("which", "disk_usage", "listdir", "stat", "is_zipfile", "is_tarfile", "Path.stat",
             "Path.read_text", "mkdtemp")
_SEPARATEUR = re.compile(r"\s*;\s*|,?\s+(?:et\s+)?(?:puis|ensuite|après ça|apres ca)\b(?!-)\s*", re.I)
_VERS = re.compile(r"(?:^|\s)(?:vers|dans|en|sous|sur|à)(?:\s+(?:le|la|l'|un|une)?\s*"
                   r"(?:fichier|dossier|répertoire|archive)?)?\s*$", re.I)
ETAPES_MAX = 5


def servibles() -> set[str]:
    from .actions_introspection import charger
    charger()
    return {f"py:{m}.{n}" for m, actions in scenarios.ACTIONS.items() for n in actions} - NON_SERVIES


def etapes(demande: str) -> list[str]:
    """Découpe sur « puis », « ensuite » et « ; », jamais à l'intérieur d'une valeur."""
    valeurs = [m.span() for m in _VALEUR.finditer(demande)]
    morceaux, debut = [], 0
    for m in _SEPARATEUR.finditer(demande):
        if not any(a < m.end() and m.start() < b for a, b in valeurs):
            morceaux.append(demande[debut:m.start()])
            debut = m.end()
    morceaux.append(demande[debut:])
    return [x.strip() for x in morceaux if x.strip(" .?!")]


def ordonner(demande: str, valeurs: list[str]) -> list[str]:
    """(source, destination), même si la phrase dit « vers B, copie A »."""
    if len(valeurs) != 2:
        return valeurs
    avant = [demande[:m.start()] for m in _VALEUR.finditer(demande)]
    entre = avant[1][len(avant[0]):]
    if _VERS.search(avant[0]) and not _VERS.search(entre):
        return valeurs[::-1]
    return valeurs


def parametres(action_id: str, valeurs: list[str]) -> dict:
    """nom -> valeur. Les valeurs arrivent dans l'ordre (source, destination)."""
    if action_id not in servibles():
        raise Refus("action_non_servie")
    module, _, nom = action_id[3:].partition(".")
    fonction = importlib.import_module(module)
    for partie in nom.split("."):
        fonction = getattr(fonction, partie)
    spec = scenarios.ACTIONS[module][nom]
    signature = inspect.signature(fonction).parameters
    # make_archive est la seule action dont une valeur imposée vaut pour une demande réelle.
    fixes = spec["fixes"] if nom == "make_archive" else {}
    requis = [p for p in spec["params"] if p in signature and p not in fixes]
    if len(valeurs) != len(requis):
        raise Refus("parametres_invalides")
    # La destination est dite en dernier, même si la signature la place en premier.
    dits = sorted(requis, key=lambda p: spec["params"][p] == "nouveau")
    donnes = dict(zip(dits, valeurs))
    if nom == "make_archive":
        donnes["base_name"] = donnes["base_name"].removesuffix(".zip")
    return {p: donnes.get(p, fixes.get(p)) for p in spec["params"] if p in donnes or p in fixes}


def ecrire_code(action_id: str, valeurs: list[str]) -> str:
    args = parametres(action_id, valeurs)
    module, _, nom = action_id[3:].partition(".")
    reste = list(args.values())
    cible = f"{module}.{nom}"
    if nom.startswith("Path."):
        cible = f"pathlib.Path({reste.pop(0)!r}).{nom[5:]}"
    appel = f"{cible}({', '.join(map(repr, reste))})"
    if nom in _LECTURES or scenarios.effets(action_id) == "lit":  # lecture : montrer le résultat
        appel = f"print({appel})"
    code = f"import {module}\n{appel}\n"
    if verifier_syntaxe(code) or auditer_blanc(code, {module}):
        raise Refus("code_rejete")
    if absents(code):
        raise Refus("absent_du_catalogue")
    return code


def traiter_naturel(demande: str, client: str = "serena") -> str:
    """Une ou plusieurs étapes (moteur/composition.py). Une seule refusée et rien n'est rendu."""
    from .composition import planifier
    return "".join(etape["code"] for etape in planifier(demande, client))
