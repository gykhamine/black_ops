"""Scripts pour l'agent : uniquement du code existant de son catalogue (socle/agentgy/cibles, eval/ compris).

Boucle : classer les cibles (nom exact, proximité, mémoire) -> écarter ce qui a échoué ou ce qui ne se
compile pas -> proposer -> l'issue revient (correction de l'agent, /v1/retour, avis d'une personne)
-> la proposition suivante en tient compte.
"""
from __future__ import annotations

import json
import re
import time
from functools import lru_cache
from pathlib import Path

from . import memoire
from .chaine import Refus
from .langage import normaliser, vecteur
from .verificateur import verifier_syntaxe

DOSSIER = Path(__file__).resolve().parents[1] / "socle" / "agentgy" / "cibles"
_AMORCE = re.compile(r"^(?:(?:calcule|calculer|donne|donner|affiche|afficher|dessine|dessiner|trace|tracer) )?"
                     r"(?:moi )?(?:(?:le|la|les|l|un|une) )?")
# Début de l'entrée attendue par l'agent -> canal du catalogue.
CANAUX = {"formule(cible)": "formule", "dessiner(dataframe, colonnes)": "graphique", "etendre(graphe)": "ontologie",
          "entrainer(X, y": "modele", "executer(enregistrement)": "document", "executer(dataframe)": "script",
          "executer(contexte=None)": "tache", "script(variables": "statistique"}
PAR_DEFAUT = {"statistique": "agentgy:statistique.auto"}  # le test choisi d'après les variables
SEUIL_DEFAUT = 0.15
PROCHE = 0.75       # une phrase confirmée aussi proche vaut pour la nouvelle
ESSAIS_MAX = 3      # au-delà, proposer autre chose serait répondre à une autre question
OUBLI = 86400       # un échec d'exécution peut venir de la machine : il est oublié après un jour


def _cle(texte: str) -> str:
    return _AMORCE.sub("", normaliser(texte))


def _racines(texte: str) -> set[str]:
    return {m[:5] for m in normaliser(texte).split() if len(m) > 2}


@lru_cache(maxsize=None)
def _fiches(canal: str) -> tuple:
    """(clés exactes, racines, vecteur du nom, vérifiée, source, nom, code)."""
    fiches = []
    for fichier in (DOSSIER / f"{canal}.jsonl", DOSSIER / "eval" / f"{canal}.jsonl"):
        if not fichier.exists():
            continue
        for brut in fichier.read_text(encoding="utf-8").splitlines():
            if not brut.strip():
                continue
            x = json.loads(brut)
            demande, nom = x["demande"], x["demande"].split(" : ")[0]
            if verifier_syntaxe(x["cible"]):
                continue
            fiches.append(({_cle(demande), _cle(nom)}, _racines(demande), vecteur(_cle(nom)),
                           bool(x.get("verifie")), x["source"], nom, x["cible"]))
    return tuple(fiches)


def _recents(passes: list[dict]) -> list[dict]:
    """Un « faux » d'une personne reste ; un échec d'exécution expire."""
    limite = time.time() - OUBLI
    return [e for e in passes if e["issue"] != "echec" or e.get("t", 0) > limite]


def _ecartees(passes: list[dict], fiches: tuple) -> set[str]:
    """Réflexion sur les échecs : la cible fautive, et toutes celles qui importent un module absent."""
    avis = {e["source"]: e for e in passes if e["issue"]}  # le dernier avis sur chaque cible l'emporte
    echecs = [e for e in avis.values() if e["issue"] in ("echec", "faux")]
    sources = {e["source"] for e in echecs}
    for module in {m for e in echecs for m in re.findall(r"No module named '(\w+)", e["erreur"])}:
        motif = re.compile(rf"^\s*(?:import|from) {module}\b", re.M)
        sources |= {f[4] for f in fiches if motif.search(f[6])}
    return sources


def trouver(demande: str, entree: str, client: str = "agentgy") -> str:
    """`entree` : la fonction que l'agent attend, par exemple « formule(cible) »."""
    canal = CANAUX[entree]
    fiches, cle = _fiches(canal), _cle(demande)
    vus = [e for e in memoire.episodes() if e["entree"] == entree]
    passes = _recents([e for e in vus if e["cle"] == cle])
    ecartees = _ecartees(passes, fiches)
    permises = [f for f in fiches if f[4] not in ecartees]
    if not permises or sum(e["issue"] == "echec" for e in passes[-ESSAIS_MAX:]) >= ESSAIS_MAX:
        raise Refus("boucle_epuisee")

    v, mots = vecteur(cle), _racines(cle)
    # Apprentissage immédiat : les phrases qu'une personne a confirmées.
    appris: dict[str, float] = {}
    for e in vus:
        if e["issue"] == "juste" and (proximite := float(v @ vecteur(e["cle"]))) >= PROCHE:
            appris[e["source"]] = max(proximite, appris.get(e["source"], 0))
    reussies = {e["source"] for e in passes if e["issue"] == "reussi"}

    def score(f) -> float:
        texte = (float(v @ f[2]) + len(mots & f[1]) / max(len(mots), 1)) / 2
        return max(texte, appris.get(f[4], 0))

    meilleure = max(permises, key=lambda f: (f[4] in appris, cle in f[0] and f[3], f[4] in reussies,
                                              score(f), f[3], f[4]))
    note, exacte = score(meilleure), meilleure[4] in appris or (cle in meilleure[0] and meilleure[3])
    if not exacte and not reussies and note < SEUIL_DEFAUT and canal in PAR_DEFAUT:
        meilleure = next((f for f in permises if f[4] == PAR_DEFAUT[canal]), meilleure)
    memoire.proposer(client, cle, entree, demande, meilleure[4], exacte)
    if exacte:
        return meilleure[6]
    reserve = "" if meilleure[3] else ", jamais exécutée"
    return (f"# Black Ops : cible la plus proche, à vérifier : {meilleure[5]} "
            f"(proximité {note:.2f}{reserve})\n{meilleure[6]}")


def signaler(client: str, demande: str, entree: str, issue: str, erreur: str = "") -> bool:
    """Observation : l'issue de la dernière proposition faite pour cette demande."""
    e = memoire.dernier(client, _cle(demande), entree)
    if e:
        memoire.juger(e["id"], issue, erreur)
    return bool(e)
