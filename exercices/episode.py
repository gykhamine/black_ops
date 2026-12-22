"""Déroule des épisodes : état sain -> faute -> symptômes -> réparation -> vérification -> état sain.

    python3 -m exercices.episode un alpha chemin
    python3 -m exercices.episode campagne 5          8 variantes x 5 fautes x 5 = 200 épisodes
    python3 -m exercices.episode preparer alpha port laisse la panne pour le superviseur
    python3 -m exercices.episode nettoyer

Tourne aussi en root. Ne touche jamais autre chose que les services « bo-exercice-* ».
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

from collecte import base, etiqueter
from collecte import services as releves
from moteur.masquage import masquer_secrets

from . import fautes, reparations, services

ETATS_SAINS = ("en_cours",)


def observer(db, ex: services.Exercice) -> tuple[int, dict]:
    """Photo, puis journal limité au dernier démarrage et ce qui a changé sur place."""
    releve = releves.relever(db, True)
    depuis = (ex.dossier / "depuis").read_text()
    # root n'a pas de journal utilisateur séparé : on lit le journal système par unité utilisateur
    unite = ["--user-unit", ex.nom] if os.geteuid() == 0 else ["--user", "-u", ex.nom]
    r = subprocess.run(["journalctl", *unite, f"--since=@{depuis}", "-o", "cat", "--no-pager"],
                       capture_output=True, text=True, errors="replace", timeout=60)
    db.execute("DELETE FROM service_journal WHERE releve_id=? AND service=?", (releve, ex.nom))
    for ligne in r.stdout.splitlines():
        message = masquer_secrets(ligne.strip())
        if message:
            base.inserer(db, "service_journal", {"releve_id": releve, "service": ex.nom, "message": message,
                                                 "gabarit": etiqueter.gabarit(message)})
    db.commit()
    return releve, symptomes(db, releve, ex)


def symptomes(db, releve: int, ex: services.Exercice) -> dict:
    """Ce qui est visible AVANT la réparation. Jamais le nom de la faute."""
    etat, resultat, code_sortie = db.execute(
        "SELECT etat, resultat, code_sortie FROM service WHERE releve_id=? AND nom=?", (releve, ex.nom)).fetchone()
    lignes = db.execute("SELECT message, gabarit FROM service_journal WHERE releve_id=? AND service=?",
                        (releve, ex.nom)).fetchall()
    ref = json.loads(ex.reference.read_text(encoding="utf-8"))
    actuel = services.etat_fichiers(ex)
    changements = {f"{cle}_{quoi}": int(ref[cle][quoi] != actuel[cle][quoi]
                                        and not (quoi == "texte" and actuel[cle]["texte"] is None))
                   for cle in ref for quoi in ("mode", "texte")}
    return {"etat": etat, "resultat": resultat or "", "code_sortie": code_sortie or 0,
            "journal": "\n".join(l[0] for l in lignes), "gabarits": sorted({l[1] for l in lignes}),
            "changements": changements}


def _malade(vu: dict) -> bool:
    return vu["etat"] not in ETATS_SAINS


def derouler(db, variante: str, faute: str) -> bool:
    services.preparer_root()
    ex = services.Exercice(variante)
    injecter, annuler = fautes.FAUTES[faute]
    liberer = None
    try:
        services.creer(ex)
        if not services.sain(ex):
            raise services.Interdit(f"{ex.nom} n'est pas sain avant la faute")
        liberer = injecter(ex)
        services.relancer(ex)
        avant, vu = observer(db, ex)
        if (faute == "aucune") == _malade(vu):
            raise services.Interdit(f"faute « {faute} » : état observé inattendu ({vu['etat']})")
        nom = reparations.ATTENDUE[faute]
        fait = subprocess.run([sys.executable, "-I", "-c", reparations.code(nom, ex)],
                              capture_output=True, timeout=120).returncode == 0
        apres = releves.relever(db, True)
        repare = int(fait and services.sain(ex))
        base.inserer(db, "episode", {
            "releve_avant": avant, "releve_apres": apres, "service": ex.nom, "faute": faute,
            "variante": variante, "reparation": nom, "repare": repare, "lieu": "user",
            "symptomes": json.dumps(vu, ensure_ascii=False),
            "fait_le": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        db.commit()
        return bool(repare)
    finally:
        if liberer:
            liberer()
        # retour à l'état sain, puis rien ne reste derrière
        if ex.reference.exists():
            annuler(ex)
        services.supprimer(ex)


def preparer(db, variante: str, faute: str) -> None:
    services.preparer_root()
    if faute == "port":
        raise services.Interdit("la faute « port » a besoin d'un intrus vivant : utiliser « un »")
    ex = services.Exercice(variante)
    services.creer(ex)
    fautes.FAUTES[faute][0](ex)
    services.relancer(ex)


def main(argv: list[str]) -> int:
    db = base.ouvrir()
    match argv:
        case ["un", variante, faute] if faute in fautes.FAUTES:
            ok = derouler(db, variante, faute)
            print("réparé" if ok else "NON réparé")
            return 0 if ok else 1
        case ["campagne", n]:
            total = echecs = 0
            for _ in range(int(n)):
                for variante in services.VARIANTES:
                    for faute in fautes.FAUTES:
                        total += 1
                        try:
                            echecs += not derouler(db, variante, faute)
                        except services.Interdit as e:
                            echecs += 1
                            print(variante, faute, e)
            print(f"{total} épisodes, {echecs} échec(s)")
            return 1 if echecs else 0
        case ["preparer", variante, faute] if faute in fautes.FAUTES:
            preparer(db, variante, faute)
            print("prêt : python3 -m moteur.superviseur proposer --user")
        case ["nettoyer"]:
            services.preparer_root()
            for variante in services.VARIANTES:
                services.supprimer(services.Exercice(variante))
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (services.Interdit, releves.SystemdIndisponible) as e:
        sys.exit(str(e))
