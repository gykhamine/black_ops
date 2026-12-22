"""Introspection des services systemd, en LECTURE SEULE.

    python3 -m collecte.services              relève et résume
    python3 -m collecte.services --user       services de la session
"""
from __future__ import annotations

import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from introspection.etat import cmd
from moteur.masquage import masquer_secrets

from . import base, etiqueter

PROPRIETES = ("Id", "Description", "LoadState", "ActiveState", "SubState", "UnitFileState", "Type", "Restart",
              "NRestarts", "Result", "ExecMainStatus", "ActiveEnterTimestampMonotonic", "MemoryCurrent",
              "TriggeredBy", "Requires", "Wants", "After")
LIENS = {"TriggeredBy": "declenche_par", "Requires": "requiert", "Wants": "souhaite", "After": "apres"}


class SystemdIndisponible(RuntimeError):
    pass


def _lire(*args) -> str:
    r = cmd(*args, delai=60, limite=sys.maxsize)
    if not r["ok"]:
        raise SystemdIndisponible(f"{' '.join(args[:3])} : {r['erreur'] or 'échec'}")
    return r["sortie"]


def noms_services(portee: list[str]) -> list[str]:
    """Unités chargées et unités installées (les modèles « x@.service » sont sans instance)."""
    noms = set()
    for commande in (("list-units", "--all"), ("list-unit-files",)):
        sortie = _lire("systemctl", *portee, *commande, "--type=service", "--plain", "--no-legend", "--no-pager")
        noms |= {l.split()[0] for l in sortie.splitlines() if l.split()}
    return sorted(n for n in noms if n.endswith(".service") and not n.endswith("@.service"))


def proprietes(portee: list[str], noms: list[str]) -> list[dict]:
    fiches = []
    for i in range(0, len(noms), 200):  # par paquets : longueur de la ligne de commande
        sortie = _lire("systemctl", *portee, "show", "-p", ",".join(PROPRIETES), "--", *noms[i:i + 200])
        for bloc in sortie.strip().split("\n\n"):
            fiche = dict(l.split("=", 1) for l in bloc.splitlines() if "=" in l)
            if fiche.get("Id"):
                fiches.append(fiche)
    return fiches


def classer(f: dict) -> str:
    if f.get("LoadState") == "masked":
        return "masque"
    if f.get("LoadState") == "not-found":
        return "introuvable"
    actif, detail = f.get("ActiveState"), f.get("SubState")
    if actif == "failed":
        return "en_echec"
    if detail == "auto-restart":
        return "en_redemarrage"
    if actif in ("active", "reloading", "activating", "deactivating"):
        return "termine" if detail == "exited" else "en_cours"
    # inactif : dormant si un socket ou une minuterie peut le réveiller
    return "dormant" if f.get("TriggeredBy") else "arrete"


def _entier(valeur):
    return int(valeur) if (valeur or "").isdigit() and int(valeur) < 2 ** 63 else None


def relever(db, utilisateur: bool = False) -> int:
    """Une photo des services. Retourne l'identifiant du relevé."""
    portee = ["--user"] if utilisateur else []
    nom_portee = "utilisateur" if utilisateur else "systeme"
    fiches = proprietes(portee, noms_services(portee))
    try:
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        boot_id = None
    precedent = dict(db.execute(
        "SELECT nom, actif_depuis FROM service WHERE releve_id=(SELECT max(id) FROM releve_services "
        "WHERE boot_id IS ? AND portee=?)", (boot_id, nom_portee)))
    releve_id = base.inserer(db, "releve_services", {
        "boot_id": boot_id, "portee": nom_portee,
        "releve_le": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    for f in fiches:
        nom, etat = f["Id"], classer(f)
        depuis = _entier(f.get("ActiveEnterTimestampMonotonic"))
        relance = bool(_entier(f.get("NRestarts"))) or bool(precedent.get(nom) and depuis and depuis != precedent[nom])
        base.inserer(db, "service", {
            "releve_id": releve_id, "nom": nom, "description": f.get("Description"),
            "load_state": f.get("LoadState"), "active_state": f.get("ActiveState"), "sub_state": f.get("SubState"),
            "unit_file_state": f.get("UnitFileState"), "genre": f.get("Type"),
            "politique_restart": f.get("Restart"), "nrestarts": _entier(f.get("NRestarts")) or 0,
            "resultat": f.get("Result"), "code_sortie": _entier(f.get("ExecMainStatus")),
            "actif_depuis": depuis, "memoire_octets": _entier(f.get("MemoryCurrent")),
            "etat": etat, "redemarre": int(relance)})
        for propriete, relation in LIENS.items():
            for cible in f.get(propriete, "").split():
                base.inserer(db, "service_lien", {"releve_id": releve_id, "service": nom,
                                                  "relation": relation, "cible": cible})
        if etat in ("en_echec", "en_redemarrage") or relance:
            journal = cmd("journalctl", *(["--user"] if utilisateur else []), "-b", "-u", nom,
                          "-o", "cat", "--no-pager", delai=60, limite=sys.maxsize)
            for ligne in journal["sortie"].splitlines():
                message = masquer_secrets(ligne.strip())
                if message:
                    base.inserer(db, "service_journal", {"releve_id": releve_id, "service": nom,
                                                         "message": message,
                                                         "gabarit": etiqueter.gabarit(message)})
    db.commit()
    return releve_id


def resume(db, releve_id: int) -> str:
    lignes = db.execute("SELECT nom, etat, redemarre, nrestarts, resultat FROM service WHERE releve_id=? "
                        "ORDER BY nom", (releve_id,)).fetchall()
    compte = Counter(l[1] for l in lignes)
    texte = [f"{len(lignes)} services : " + ", ".join(f"{n} {e}" for e, n in compte.most_common())]
    for nom, etat, redemarre, nrestarts, resultat in lignes:
        if etat in ("en_echec", "en_redemarrage"):
            texte.append(f"  {etat:15} {nom} (résultat : {resultat}, redémarrages auto : {nrestarts})")
        elif redemarre:
            texte.append(f"  {'redémarré':15} {nom} ({etat}, redémarrages auto : {nrestarts})")
    return "\n".join(texte)


if __name__ == "__main__":
    db = base.ouvrir()
    try:
        print(resume(db, relever(db, "--user" in sys.argv)))
    except SystemdIndisponible as e:
        sys.exit(f"systemd indisponible : {e}")
