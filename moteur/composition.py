"""Composition : une demande -> un plan d'actions du catalogue -> du code, sans rien deviner.

Chaque étape est vérifiée contre l'état que laissent les précédentes (disque simulé ; le disque
réel est lu à l'instant de la demande pour les chemins absolus de Serena). Rien n'est exécuté.
Une référence (« copie-la », « le dossier ») n'est résolue que si un seul élément convient.
"""
from __future__ import annotations

import json
import os
import re
import zipfile
from pathlib import Path

from collecte import scenarios

from . import domaines, systeme
from .systeme import Refus

_VERBES = (r"(?:copie|copier|déplace|déplacer|supprime|supprimer|efface|liste|lister|crée|créer|renomme|renommer|"
           r"décompresse|extrais|compresse|archive|affiche|lis|vérifie|montre)\b")
_LIAISON = re.compile(rf"(?:\s*,\s*|\s+et\s+)(?={_VERBES}|(?:la|le|les)\s+\w+(?:er|ir)\b)", re.I)
# Négation, condition, répétition : le catalogue ne sait pas les exprimer.
# « ce fichier ne sert plus » reste permis : seule une négation portant sur un verbe d'action refuse.
_NON_GERE = re.compile(rf"\b(?:ne\s+|n')(?:(?:surtout\s+)?(?:pas|jamais)\s+)?(?:(?:le|la|les)\s+)?{_VERBES}|\bsinon\b|\bs'il\b|^\s*si\b|,\s*si\b|\bsauf\b|\bchaque\b|\btou(?:s|tes) les\b", re.I)
_PLURIEL = re.compile(r"-les\b|^\s*les\s+\w+(?:er|ir)\b|\bces (?:fichiers|dossiers|archives)\b", re.I)
_ENCLITIQUE = re.compile(r"-(la|le)\b", re.I)
_PROCLITIQUE = re.compile(r"^\s*(la|le)\s+(?!fichier\b|dossier\b)(\w+(?:er|ir))\b", re.I)
_DEDANS = re.compile(r"\b(?:là-)?dedans\b", re.I)
_NOMINAL = re.compile(r"(?:\b(?:le|ce|cet|du|au)\s+|\bcette\s+|\bl')(dossier|fichier|archive|répertoire)\b"
                      r"(?!\s*(?:['\"«~/.]|[\w-]+\.\w))", re.I)
_TYPES = {"dossier": "dossier", "répertoire": "dossier", "fichier": "fichier", "archive": "zip"}


def morceaux(demande: str) -> list[str]:
    """Découpe de systeme.etapes, plus « et » / « , » quand un verbe d'action suit."""
    resultat = []
    for partie in systeme.etapes(demande):
        valeurs = [m.span() for m in systeme._VALEUR.finditer(partie)]
        debut = 0
        for m in _LIAISON.finditer(partie):
            if not any(a < m.end() and m.start() < b for a, b in valeurs):
                resultat.append(partie[debut:m.start()].strip())
                debut = m.end()
        resultat.append(partie[debut:].strip())
    return [x for x in resultat if x]


def _hors_valeurs(texte: str) -> str:
    return systeme._VALEUR.sub(" V ", texte)


class Disque:
    """Ce que l'on sait de chaque chemin : « fichier », « dossier », « zip », « absent » ou None (inconnu)."""

    def __init__(self, lire_reel: bool):
        self.lire_reel, self.etat, self.opaques = lire_reel, {}, set()

    def type(self, chemin: str) -> str | None:
        c = os.path.normpath(chemin)
        if c in self.etat:
            return self.etat[c]
        parent = os.path.dirname(c)
        while parent and parent != os.path.dirname(parent):
            if self.etat.get(parent) == "absent":
                return "absent"
            parent = os.path.dirname(parent)
        # Un chemin relatif dépend du dossier du client, inconnu du serveur.
        if not (self.lire_reel and os.path.isabs(c)):
            return None
        if os.path.isdir(c):
            return "dossier"
        if os.path.isfile(c):
            return "zip" if zipfile.is_zipfile(c) else "fichier"
        return "absent"

    def poser(self, chemin: str, genre: str | None) -> None:
        c = os.path.normpath(chemin)
        if genre == "absent":
            self.opaques.discard(c)
            for autre in list(self.etat):
                if autre.startswith(c + os.sep):
                    del self.etat[autre]
        self.etat[c] = genre

    def vide(self, chemin: str) -> bool:
        c = os.path.normpath(chemin)
        if c in self.opaques:
            return False
        if any(k.startswith(c + os.sep) and v != "absent" for k, v in self.etat.items()):
            return False
        if self.lire_reel and os.path.isabs(c) and os.path.isdir(c):
            try:
                return all(self.etat.get(os.path.join(c, n)) == "absent" for n in os.listdir(c))
            except OSError:
                return True
        return True

    def exiger_parent(self, chemin: str) -> None:
        parent = os.path.dirname(os.path.normpath(chemin))
        if parent and self.type(parent) in ("absent", "fichier", "zip"):
            raise Refus("echec_prevu_parent_absent")


def simuler(disque: Disque, action_id: str, args: dict) -> list[str]:
    """Vérifie l'étape et l'applique au disque simulé. Rend les chemins qui existent ensuite."""
    module, _, nom = action_id[3:].partition(".")
    roles = scenarios.ACTIONS[module][nom]["params"]
    source = destination = None
    for p, v in args.items():
        if roles[p] in ("fichier", "dossier", "zip", "tar"):
            source = (v, roles[p])
        elif roles[p] == "nouveau":
            destination = v

    genre = None
    if source:
        chemin, voulu = source
        genre = disque.type(chemin)
        accepte = {"fichier": ("fichier", "zip"), "dossier": ("dossier",), "zip": ("zip",), "tar": ("fichier",)}[voulu]
        if genre == "absent":
            raise Refus("echec_prevu_source_absente")
        if genre is not None and genre not in accepte:
            raise Refus("echec_prevu_type_source")
        if genre is None:
            genre = "fichier" if voulu == "tar" else voulu
            disque.poser(chemin, genre)

    if nom in ("rmtree", "remove", "Path.unlink", "rmdir", "Path.rmdir"):
        if nom.endswith("rmdir") and not disque.vide(source[0]):
            raise Refus("echec_prevu_dossier_non_vide")
        disque.poser(source[0], "absent")
        return []

    if destination is None:
        return [source[0]] if source else []

    if nom == "make_archive":
        produit = destination + ".zip"
        disque.exiger_parent(produit)
        if disque.type(produit) == "dossier":
            raise Refus("echec_prevu_destination_existe")
        disque.poser(produit, "zip")
        return [source[0], produit]

    existe = disque.type(destination)
    produit = destination
    if nom in ("mkdir", "Path.mkdir", "makedirs"):
        if existe not in (None, "absent"):
            raise Refus("echec_prevu_destination_existe")
        if nom != "makedirs":
            disque.exiger_parent(produit)
        disque.poser(produit, "dossier")
    elif nom == "Path.touch":
        disque.exiger_parent(produit)
        if existe in (None, "absent"):
            disque.poser(produit, "fichier")
    elif nom == "unpack_archive":
        if existe in ("fichier", "zip"):
            raise Refus("echec_prevu_destination_existe")
        disque.poser(produit, "dossier")
        disque.opaques.add(os.path.normpath(produit))
        return [source[0], produit]
    elif nom == "copytree":
        if existe not in (None, "absent"):
            raise Refus("echec_prevu_destination_existe")
        if os.path.normpath(produit).startswith(os.path.normpath(source[0]) + os.sep):
            raise Refus("echec_prevu_destination_dans_source")
        disque.poser(produit, "dossier")
        disque.opaques.add(os.path.normpath(produit))
    else:  # copy, copy2, copyfile, move, rename, replace
        if existe == "dossier":
            if nom not in ("copy", "copy2", "move"):
                raise Refus("echec_prevu_destination_existe")
            produit = os.path.join(destination, os.path.basename(os.path.normpath(source[0])))
        else:
            disque.exiger_parent(produit)
        if os.path.normpath(produit) == os.path.normpath(source[0]):
            raise Refus("echec_prevu_meme_fichier")
        disque.poser(produit, genre)

    if nom in ("move", "rename", "replace", "Path.rename"):
        disque.poser(source[0], "absent")
        return [produit]
    return [source[0], produit] if source else [produit]


def consequences(avant: dict, apres: dict, cibles: list[str]) -> dict:
    """Ce que l'étape change : créé, écrasé (contenu perdu), supprimé. `cibles` : chemins écrits."""
    ecrits = [c for c in cibles if apres.get(c) != "absent"]
    return {"cree": [c for c in ecrits if avant.get(c) in (None, "absent")],
            "ecrase": [c for c in ecrits if avant.get(c) in ("fichier", "zip")],
            # Retirés par l'étape, descendants d'un dossier compris.
            "supprime": [c for c, g in avant.items() if g != "absent"
                         and (apres.get(c) == "absent" or (c not in apres and g is not None))]}


def raisonner(plan: list[dict]) -> list[dict]:
    """Relit le plan entier : ce qu'une étape défait ou détruit de ce qu'une autre a construit."""
    crees, remarques = {}, []
    for etape in plan:
        c = etape["consequences"]
        for chemin in c["ecrase"]:
            remarques.append({"etape": etape["etape"], "code": "contenu_ecrase", "chemin": chemin,
                              "construit_par": crees.get(chemin)})
        for chemin in c["supprime"]:
            # Un déplacement n'annule rien : le contenu existe ailleurs.
            if chemin in crees and not c["cree"]:
                remarques.append({"etape": etape["etape"], "code": "travail_annule", "chemin": chemin,
                                  "construit_par": crees.pop(chemin)})
        for chemin in c["cree"]:
            crees[chemin] = etape["etape"]
    return remarques


def _unique(candidats: list[str]) -> str:
    if len(candidats) != 1:
        raise Refus("reference_ambigue" if candidats else "reference_introuvable")
    return candidats[0]


def resoudre(texte: str, historique: list[list[str]], disque: Disque) -> str:
    """Remplace chaque référence par la valeur entre guillemets qu'elle désigne."""
    nu = _hors_valeurs(texte)
    if _PLURIEL.search(nu):
        raise Refus("reference_plurielle")
    if not historique:
        return texte

    existants = list(dict.fromkeys(os.path.normpath(c) for etape in historique for c in etape
                                   if disque.type(c) != "absent"))
    derniers = [c for c in historique[-1] if disque.type(c) != "absent"]

    def citer(chemin: str) -> str:
        if "'" in chemin and '"' in chemin:
            raise Refus("parametres_invalides")
        return f'"{chemin}"' if "'" in chemin else f"'{chemin}'"

    def pronom(genre: str) -> str:
        # « la » : une archive ; « le » : un fichier ou un dossier. Type inconnu : reste candidat.
        permis = ("zip", None) if genre.lower() == "la" else ("fichier", "dossier", "zip", None)
        candidats = [c for c in derniers if disque.type(c) in permis]
        if genre.lower() == "le" and len(candidats) > 1:
            non_zip = [c for c in candidats if disque.type(c) != "zip"]
            candidats = non_zip or candidats
        return citer(_unique(candidats))

    # Les valeurs déjà écrites ne sont jamais touchées.
    sorties, fin = [], 0
    spans = [m.span() for m in systeme._VALEUR.finditer(texte)] + [(len(texte), len(texte))]
    for a, b in spans:
        bout = texte[fin:a]
        if fin == 0:
            bout = _PROCLITIQUE.sub(lambda m: f"{m.group(2)} {pronom(m.group(1))}", bout)
        bout = _ENCLITIQUE.sub(lambda m: " " + pronom(m.group(1)), bout)
        bout = _DEDANS.sub(lambda m: "dans " + citer(_unique([c for c in derniers if disque.type(c) == "dossier"])), bout)
        if not (a < len(texte) and re.search(r"(?:dossier|fichier|archive|répertoire)\s*$", bout, re.I)):
            bout = _NOMINAL.sub(lambda m: m.group(0) + " " + citer(_unique(
                [c for c in existants if disque.type(c) == _TYPES[m.group(1).lower()]])), bout)
        sorties.append(bout + texte[a:b])
        fin = b
    return "".join(sorties)


def _autoriser(action_id: str, client: str) -> None:
    # agentgy exécute la réponse : pas de suppression ni de déplacement sur une phrase.
    if client != "serena" and "supprime" in scenarios.effets(action_id):
        raise Refus("action_interdite")
    fichier = Path(__file__).resolve().parents[1] / "cles" / "exclusions.json"
    if action_id in json.loads(fichier.read_text(encoding="utf-8")).get(client, []):
        raise Refus("action_interdite")


def planifier(demande: str, client: str = "serena") -> list[dict]:
    """Plan complet et vérifié. Un seul refus annule tout ; `e.etape` dit où."""
    parties = morceaux(demande)
    if not 0 < len(parties) <= systeme.ETAPES_MAX:
        raise Refus("demande_non_reconnue")
    disque = Disque(lire_reel=client == "serena")
    historique, plan = [], []
    for n, partie in enumerate(parties, 1):
        try:
            if _NON_GERE.search(_hors_valeurs(partie)):
                raise Refus("demande_conditionnelle_ou_negative")
            texte = resoudre(partie, historique, disque)
            action_id, probabilite = systeme.choisir_action(texte)
            if action_id == "hors_liste" or probabilite < systeme.SEUIL:
                raise Refus("demande_non_reconnue")
            _autoriser(action_id, client)
            valeurs = systeme.ordonner(texte, systeme.extraire(texte)[1])
            # Une archive .zip est toujours la sortie de make_archive, quel que soit l'ordre dit.
            if action_id == "py:shutil.make_archive" and len(valeurs) == 2 \
                    and valeurs[0].endswith(".zip") and not valeurs[1].endswith(".zip"):
                valeurs = valeurs[::-1]
            code = systeme.ecrire_code(action_id, valeurs)
            args = systeme.parametres(action_id, valeurs)
            # Le modèle d'issue ne voit que le disque réel : valable pour la première étape seule.
            if n == 1 and client == "serena":
                echec = systeme.echec_prevu(action_id, args)
                if echec:
                    raise Refus(f"echec_prevu_{echec}")
            # Les chemins sont observés avant, pour savoir ce que l'étape détruit.
            roles = scenarios.ACTIONS[action_id[3:].partition(".")[0]][action_id[3:].partition(".")[2]]["params"]
            chemins = {os.path.normpath(v): roles[p] for p, v in args.items() if roles[p] != "texte"}
            avant = {**{c: disque.type(c) for c in chemins}, **disque.etat}
            historique.append(simuler(disque, action_id, args))
            sources = {c for c, role in chemins.items() if role != "nouveau"}
            # Créer ce qui existe déjà (touch, makedirs) n'écrase rien.
            deja = action_id.endswith(("mkdir", "makedirs", "touch")) and any(
                avant.get(c) not in (None, "absent") for c in chemins)
            cibles = [] if deja else [c for c in map(os.path.normpath, historique[-1]) if c not in sources]
        except Refus as e:
            e.etape = n
            raise
        plan.append({"etape": n, "demande": texte, "action": action_id,
                     "confiance": round(probabilite, 3), "arguments": args, "code": code,
                     "discipline": domaines.de_action(action_id),
                     "consequences": consequences(avant, disque.etat, cibles)})
    for remarque in raisonner(plan):
        plan[remarque["etape"] - 1].setdefault("remarques", []).append(remarque)
    return plan
