"""Le chef de chantier : plan -> routeur -> expert -> vérification par exécution -> reprise.

    python3 -m orchestrateur.chef "crée le dossier 'x' puis copie 'a.txt' dans 'x'"

Un seul bloc qui échoue annule tout : aucun code partiel n'est rendu. Rien n'est exécuté hors du bac.
Chaque essai est noté dans donnees/chantiers.jsonl (secrets masqués) : la matière à apprendre.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from collecte import base
from moteur.masquage import masquer_secrets
from moteur.routeur import charger_cles, classer

from .chantier import Tache, decouper
from .experts import EXPERTS, REFUS
from .verification import verifier

FICHES = Path(__file__).resolve().parents[1] / "cles" / "experts.json"
ESSAIS_MAX = 3


@dataclass
class Resultat:
    ok: bool
    code: str = ""
    langage: str = "python"
    motif: str = ""
    preuve: str = ""          # « verifie » seulement si tous les blocs l'ont été
    blocs: list[dict] = field(default_factory=list)


def _noter(ligne: dict) -> None:
    try:
        chemin = base.dossier_donnees() / "chantiers.jsonl"
        with os.fdopen(os.open(chemin, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except OSError:
        return  # la note ne doit jamais empêcher de répondre


def _blocs(taches: list[Tache], fiches: dict) -> list[tuple[list[Tache], list[str]]]:
    """Les tâches voisines d'un même expert groupable forment un bloc : « copie-la » reste compris."""
    blocs: list[tuple[list[Tache], list[str]]] = []
    for tache in taches:
        ordre = [nom for nom, _ in classer(tache.plan["demande"], fiches) if nom in EXPERTS]
        if blocs and ordre and blocs[-1][1][0] == ordre[0] and EXPERTS[ordre[0]].groupable:
            blocs[-1][0].append(tache)
        else:
            blocs.append(([tache], ordre))
    return blocs


def _resoudre_bloc(parties: list[str], ordre: list[str], client: str, exiger_preuve: bool):
    """(candidat ou None, verdict, motif) : l'expert suivant reprend après un refus ou un échec."""
    essais, motif = 0, "demande_non_reconnue"
    for nom in ordre:
        expert = EXPERTS[nom]
        if essais >= ESSAIS_MAX or (len(parties) > 1 and not expert.groupable):
            continue
        try:
            candidat = expert.proposer(parties, client)
        except REFUS as e:
            # Le refus du mieux classé est le plus parlant.
            if motif == "demande_non_reconnue":
                motif = str(e)
            continue
        essais += 1
        verdict, raison = verifier(candidat)
        _noter({"client": client, "expert": nom, "demande": masquer_secrets(" puis ".join(parties))[:500],
                "verdict": verdict, "motif": masquer_secrets(raison)[-500:]})
        if verdict == "verifie" or (verdict == "non_verifiable" and not exiger_preuve):
            return candidat, verdict, raison
        motif = f"{verdict} : {raison}"
    return None, "echec", motif


def resoudre(demande: str, client: str = "serena", exiger_preuve: bool = False) -> Resultat:
    if client not in ("serena", "agentgy"):
        return Resultat(False, motif="client_inconnu")
    racine = decouper(demande)
    if not racine.enfants:
        return Resultat(False, motif="demande_non_reconnue")
    blocs = _blocs(racine.enfants, charger_cles(FICHES))
    # Une référence (« copie-la ») routée ailleurs serait perdue : la suite entière est d'abord
    # proposée d'un seul tenant à l'expert des actions.
    if len(blocs) > 1:
        try:
            EXPERTS["actions"].proposer([t.plan["demande"] for t in racine.enfants], client)
        except REFUS:
            pass  # plusieurs experts sont vraiment nécessaires
        else:
            blocs = [(racine.enfants, ["actions"])]
    codes, details, verdicts, langages = [], [], [], set()
    for taches, ordre in blocs:
        parties = [t.plan["demande"] for t in taches]
        candidat, verdict, motif = _resoudre_bloc(parties, ordre, client, exiger_preuve)
        details.append({"taches": [t.id for t in taches], "demande": parties,
                        "expert": candidat.expert if candidat else None, "verdict": verdict, "motif": motif})
        if candidat is None:
            return Resultat(False, motif=motif, blocs=details)
        codes.append(candidat.code)
        verdicts.append(verdict)
        langages.add(candidat.langage)
    if len(codes) > 1 and langages != {"python"}:
        return Resultat(False, motif="melange_python_et_shell", blocs=details)
    preuve = "verifie" if all(v == "verifie" for v in verdicts) else "non_verifiable"
    return Resultat(True, "".join(codes), langages.pop(), preuve=preuve, blocs=details)


def main(arguments: list[str]) -> int:
    options = argparse.ArgumentParser(description="Résout une demande avec les experts de Black Ops")
    options.add_argument("demande")
    options.add_argument("--client", choices=("serena", "agentgy"), default="serena")
    options.add_argument("--preuve", action="store_true", help="refuser tout code non essayé")
    o = options.parse_args(arguments)
    r = resoudre(o.demande, o.client, o.preuve)
    print(json.dumps(asdict(r), ensure_ascii=False, indent=1))
    return 0 if r.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
