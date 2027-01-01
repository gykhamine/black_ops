"""Les experts : chacun prend de petites tâches et rend un candidat vérifiable, ou refuse.

Ajouter un expert : une classe avec `nom`, `groupable` et `proposer`, une entrée dans EXPERTS
et quelques exemples de demandes dans cles/experts.json (pour le routeur).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from collecte import scenarios
from moteur import chaine, composition, systeme
from moteur.admin_lecture import commande_lecture
from moteur.verif_catalogue import commande_absente

REFUS = (chaine.Refus, systeme.Refus)
_SOURCES = ("fichier", "dossier", "zip", "tar")


class NonVerifiable(Exception):
    """Le candidat ne peut pas être essayé dans le bac à sable."""


@dataclass
class Candidat:
    expert: str
    code: str
    langage: str = "python"
    chemins: list[str] = field(default_factory=list)       # valeurs de chemin écrites dans le code
    preparation: list[list[str]] = field(default_factory=list)   # [genre, chemin] à créer avant l'essai
    attendus: list[list[str]] = field(default_factory=list)      # [chemin, present | absent | pdf]
    sans_preuve: str = ""                                   # pourquoi l'essai est impossible
    plan: list[dict] = field(default_factory=list)


def _sous(chemin: str, dossiers: set[str]) -> bool:
    return any(chemin.startswith(d + os.sep) for d in dossiers)


def essai_du_plan(plan: list[dict], client: str) -> tuple[list[str], list[list[str]], list[list[str]]]:
    """(chemins, préparation, état attendu) déduits d'un plan de moteur/composition.py."""
    chemins, preparation, connus, remplis, attendu = [], [], set(), set(), {}
    for etape in plan:
        module, _, nom = etape["action"][3:].partition(".")
        roles = scenarios.ACTIONS[module][nom]["params"]
        # Les sources d'abord : une destination peut partager leur dossier.
        for parametre, valeur in sorted(etape["arguments"].items(), key=lambda a: roles[a[0]] == "nouveau"):
            role = roles[parametre]
            if role not in (*_SOURCES, "nouveau"):
                continue
            chemin = os.path.normpath(valeur)
            chemins.append(valeur)
            if role in _SOURCES and chemin not in connus:
                if _sous(chemin, remplis):
                    raise NonVerifiable("source_issue_d_une_copie_ou_d_une_archive")
                preparation.append([role, chemin])
            elif role == "nouveau":
                parent = os.path.dirname(chemin)
                # Un chemin absolu de Serena est réel : son parent n'est créé que s'il existe vraiment.
                reel = client == "serena" and os.path.isabs(chemin)
                if parent and parent != os.sep and parent not in connus and (not reel or os.path.isdir(parent)):
                    preparation.append(["dossier", parent])
                    connus.add(parent)
                # Copier ou déplacer VERS un dossier existant : il doit exister aussi dans le bac.
                produits = [*etape["consequences"]["cree"], *etape["consequences"]["ecrase"]]
                if chemin not in connus and any(os.path.dirname(c) == chemin for c in produits) \
                        and nom in ("copy", "copy2", "move"):
                    preparation.append(["dossier", chemin])
                if nom in ("copytree", "unpack_archive"):
                    remplis.add(chemin)
            connus.add(chemin)
        for cle in ("cree", "ecrase"):
            attendu.update({c: "present" for c in etape["consequences"][cle]})
        attendu.update({c: "absent" for c in etape["consequences"]["supprime"]})
    return chemins, preparation, [[c, e] for c, e in attendu.items()]


class Actions:
    """Suite d'actions du catalogue (shutil, os, pathlib...), références comprises."""
    nom, groupable = "actions", True

    def proposer(self, parties: list[str], client: str) -> Candidat:
        plan = composition.planifier(" puis ".join(parties), client)
        candidat = Candidat(self.nom, "".join(e["code"] for e in plan), plan=plan)
        try:
            candidat.chemins, candidat.preparation, candidat.attendus = essai_du_plan(plan, client)
        except NonVerifiable as e:
            candidat.sans_preuve = str(e)
        return candidat


class CreerPdf:
    """Appel structuré creer_pdf(...) -> gabarit vérifié."""
    nom, groupable = "creer_pdf", False
    CLES = {"serena": "serena.creer_pdf", "agentgy": "agent.creer_pdf"}

    def proposer(self, parties: list[str], client: str) -> Candidat:
        arguments = chaine.lire_arguments(parties[0])  # refuse tout ce qui n'est pas un appel
        code = chaine.traiter(parties[0], self.CLES[client])
        images, sortie = arguments["images"], arguments["sortie"]
        preparation = [["image", i] for i in images]
        if os.path.dirname(sortie):
            preparation.append(["dossier", os.path.dirname(sortie)])
        return Candidat(self.nom, code, chemins=[*images, sortie], preparation=preparation,
                        attendus=[[sortie, "pdf"]])


class Lecture:
    """Commande shell en lecture seule."""
    nom, groupable = "lecture", False

    def proposer(self, parties: list[str], client: str) -> Candidat:
        commande = commande_lecture(parties[0])
        if not commande:
            raise chaine.Refus("demande_non_reconnue")
        if commande_absente(commande):
            raise chaine.Refus("absent_du_catalogue")
        # Dans le bac, ni services ni réseau : le résultat ne prouverait rien.
        return Candidat(self.nom, commande, langage="bash", sans_preuve="commande_systeme")


EXPERTS = {e.nom: e for e in (Actions(), CreerPdf(), Lecture())}
