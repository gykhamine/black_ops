"""Droits, SELinux, Polkit, ports, pare-feu, journal, arbre : LECTURE SEULE (étape 6).

Aucun mot de passe saisi (sudo -n). Une sonde absente est notée « absent ».

    python3 -m collecte.contexte [--arbre DOSSIER] [--journal]
"""
from __future__ import annotations

import json
import os
import pwd
import stat
import sys
from datetime import datetime, timezone

from introspection.etat import cmd
from moteur.masquage import masquer_secrets

from . import base, etiqueter


def _sonde(*args) -> str:
    r = cmd(*args)
    if r["erreur"] == "absent":
        return "absent"
    texte = r["sortie"] if r["ok"] else f"refus : {r['erreur']}"
    return masquer_secrets(texte.strip())


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def relever(db) -> int:
    """Un relevé identique au précédent est réutilisé (les essais restent comparables)."""
    ligne = {
        "uid": os.getuid(),
        "sudo": _sonde("sudo", "-n", "-l"),
        "polkit": _sonde("pkaction"),
        "selinux": _sonde("getenforce"),
        "ports_ecoute": "\n".join(sorted(_sonde("ss", "-H", "-tuln").splitlines())),
        "connexions_sortantes": _sonde("ss", "-H", "-tun", "state", "established"),
        "pare_feu": _sonde("firewall-cmd", "--state"),
    }
    stables = ("uid", "sudo", "polkit", "selinux", "ports_ecoute", "pare_feu")
    existant = db.execute(
        "SELECT id FROM contexte WHERE " + " AND ".join(f"{c} IS ?" for c in stables),
        [ligne[c] for c in stables]).fetchone()
    if existant:
        return existant[0]
    identifiant = base.inserer(db, "contexte", dict(ligne, releve_le=_maintenant()))
    db.commit()
    return identifiant


def relever_arbre(db, racine: str) -> int:
    """Droits, propriétaire et label SELinux ; les liens ne sont pas suivis."""
    n, quand = 0, _maintenant()
    for dossier, sous, fichiers in os.walk(racine):
        for chemin in [dossier] + [os.path.join(dossier, f) for f in fichiers]:
            try:
                s = os.lstat(chemin)
            except OSError:
                continue
            try:
                label = os.getxattr(chemin, "security.selinux", follow_symlinks=False).decode().rstrip("\0")
            except OSError:
                label = None
            try:
                proprietaire = pwd.getpwuid(s.st_uid).pw_name
            except KeyError:
                proprietaire = str(s.st_uid)
            base.inserer(db, "arbre", {
                "chemin": chemin, "parent": os.path.dirname(chemin),
                "type": "dossier" if stat.S_ISDIR(s.st_mode) else "lien" if stat.S_ISLNK(s.st_mode) else "fichier",
                "droits": stat.filemode(s.st_mode), "proprietaire": proprietaire,
                "label_selinux": label, "releve_le": quand})
            n += 1
    db.commit()
    return n


def relever_journal(db) -> int:
    """Erreurs du démarrage courant et refus SELinux, secrets masqués."""
    sources = {
        "journalctl": cmd("journalctl", "-b", "-p", "err", "--no-pager", "-o", "cat"),
        "ausearch": cmd("ausearch", "-m", "avc", "-ts", "boot"),
    }
    db.execute("DELETE FROM journal WHERE essai_id IS NULL")
    n = 0
    for source, r in sources.items():
        for ligne in r["sortie"].splitlines():
            message = masquer_secrets(ligne.strip())
            if message:
                base.inserer(db, "journal", {"essai_id": None, "source": source, "message": message,
                                             "gabarit": etiqueter.gabarit(message)})
                n += 1
    db.commit()
    return n


if __name__ == "__main__":
    db = base.ouvrir()
    print("contexte", relever(db))
    if "--arbre" in sys.argv:
        print("arbre", relever_arbre(db, sys.argv[sys.argv.index("--arbre") + 1]))
    if "--journal" in sys.argv:
        print("journal", relever_journal(db))
