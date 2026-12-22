"""Introspection de /var, en LECTURE SEULE.

    python3 -m collecte.var [RACINE]          sudo pour les journaux réservés à root

Journaux (/var/log, y compris .gz, et journald) : les messages sont gardés SANS leurs valeurs, secrets
masqués, avec leur nombre. Caches, bases et le reste : inventaire, et tout fichier texte est lu de même. Lecture ligne à ligne, bornée, pour tenir sous 500 Mo de mémoire.
"""
from __future__ import annotations

import gzip
import json
import os
import stat
import subprocess
import sys
import time
from collections import Counter, deque
from datetime import datetime, timezone

from moteur.masquage import masquer_secrets

from . import base, etiqueter

PROFONDEUR = 3          # dossiers regroupés au-delà
LIGNES_MAX = 5000       # dernières lignes de chaque journal
JOURNALD_MAX = 20000
MOTIFS_MAX = 50000      # garde-fou mémoire


def _gabarit(message: str) -> str:
    return etiqueter.gabarit(masquer_secrets(message.strip()))[:200]


def _est_journal(chemin: str) -> bool:
    nom = os.path.basename(chemin)
    return not nom.startswith(("wtmp", "btmp", "lastlog", "faillog")) and not nom.endswith((".journal", ".journal~", ".xz", ".zst", ".bz2"))


def _lire_journal(chemin: str) -> Counter:
    ouvrir = gzip.open if chemin.endswith(".gz") else open
    with ouvrir(chemin, "rb") as f:
        if b"\0" in f.read(1024):
            return Counter()
        f.seek(0)
        dernieres = deque(iter(lambda: f.readline(4096), b""), maxlen=LIGNES_MAX)
    return Counter(g for l in dernieres if (g := _gabarit(l.decode(errors="replace"))))


def journald() -> Counter:
    """(unité, message sans valeurs, priorité) -> nombre. Vide si journalctl n'est pas disponible."""
    compte = Counter()
    try:
        p = subprocess.Popen(["journalctl", "-b", "-n", str(JOURNALD_MAX), "-o", "json", "--no-pager"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
    except OSError:
        return compte
    with p:
        for ligne in p.stdout:
            try:
                e = json.loads(ligne)
                message, priorite = e["MESSAGE"], int(e["PRIORITY"])
            except (ValueError, KeyError, TypeError):
                continue
            if isinstance(message, str) and (g := _gabarit(message)):
                source = e.get("_SYSTEMD_UNIT") or e.get("SYSLOG_IDENTIFIER") or "noyau"
                compte[str(source), g, priorite] += 1
    return compte


def relever(db, racine: str = "/var") -> int:
    racine = os.path.abspath(racine)
    releve = base.inserer(db, "releve_var", {
        "racine": racine, "releve_le": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    donnees = str(base.dossier_donnees().resolve())
    maintenant = time.time()
    dossiers: dict[str, list] = {}
    evenements: Counter = Counter()

    def groupe(dossier: str) -> list:
        parties = os.path.relpath(dossier, racine).split(os.sep)[:PROFONDEUR]
        # fichiers, octets, ouverts à tous, setuid, refus, dernière modification
        return dossiers.setdefault(os.path.normpath(os.path.join(racine, *parties)), [0, 0, 0, 0, 0, 0.0])

    def refus(e: OSError):
        groupe(e.filename or racine)[4] += 1

    for dossier, sous, fichiers in os.walk(racine, onerror=refus):
        if os.path.realpath(dossier) == donnees:
            sous.clear()
            continue
        sous.sort(key=lambda n: (n != "log", n))  # les journaux d'abord, avant la borne
        g = groupe(dossier)
        for nom in fichiers:
            chemin = os.path.join(dossier, nom)
            try:
                s = os.lstat(chemin)
            except OSError:
                g[4] += 1
                continue
            if not stat.S_ISREG(s.st_mode):
                continue
            g[0] += 1
            g[1] += s.st_size
            g[2] += bool(s.st_mode & 0o002)
            g[3] += bool(s.st_mode & stat.S_ISUID)
            g[5] = max(g[5], s.st_mtime)
            if _est_journal(chemin) and len(evenements) < MOTIFS_MAX:
                try:
                    source = os.path.relpath(chemin, racine)
                    for motif, n in _lire_journal(chemin).items():
                        evenements[source, motif, None] += n
                except (OSError, EOFError):
                    g[4] += 1
    if racine == "/var":
        evenements.update(journald())

    for chemin, (f, o, a, su, r, m) in dossiers.items():
        base.inserer(db, "dossier_var", {
            "releve_id": releve, "chemin": chemin, "fichiers": f, "octets": o, "ouverts_a_tous": a, "setuid": su,
            "refus": r, "age_jours": max(0.0, (maintenant - m) / 86400) if m else 0.0})
    for (source, motif, priorite), n in evenements.items():
        base.inserer(db, "evenement_var", {"releve_id": releve, "source": source, "gabarit": motif,
                                           "priorite": priorite, "nombre": n})
    db.commit()
    return releve


def resume(db, releve: int) -> str:
    d, f, o, r = db.execute("SELECT count(*), sum(fichiers), sum(octets), sum(refus) FROM dossier_var "
                            "WHERE releve_id=?", (releve,)).fetchone()
    m, s = db.execute("SELECT count(*), count(DISTINCT source) FROM evenement_var WHERE releve_id=?",
                      (releve,)).fetchone()
    return (f"/var : {f or 0} fichiers, {(o or 0) / 1e9:.1f} Go, {d} dossiers, {r or 0} refus ; "
            f"{m} messages distincts de {s} sources")


if __name__ == "__main__":
    db = base.ouvrir()
    print(resume(db, relever(db, *sys.argv[1:2])))
