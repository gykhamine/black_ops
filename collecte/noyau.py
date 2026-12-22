"""Le noyau vu comme des fichiers : parcours de /proc, /sys, /dev et /run, en LECTURE SEULE.

    python3 -m collecte.noyau

Prévu pour tourner en root : tout est parcouru et tout fichier est lu (début du fichier).
Deux limites : un nœud de périphérique n'est jamais ouvert (ouvrir /dev/watchdog peut redémarrer la
machine ; sa description est lue dans /sys), et les valeurs secrètes reconnues sont masquées en base.
Une lecture qui bloque est abandonnée après une seconde.
"""
from __future__ import annotations

import os
import signal
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

from moteur.masquage import masquer_secrets

from . import base

RACINES = ("/proc", "/sys", "/dev", "/run")
LU_MAX = 4096
ENTREES_MAX = 400_000
_GENRES = ((stat.S_ISREG, "fichier"), (stat.S_ISDIR, "dossier"), (stat.S_ISLNK, "lien"),
           (stat.S_ISCHR, "caractere"), (stat.S_ISBLK, "bloc"), (stat.S_ISSOCK, "socket"), (stat.S_ISFIFO, "tube"))


class _Bloque(Exception):
    pass


def _abandon(*_):
    raise _Bloque


def _valeur(chemin: str) -> str | None:
    ancien = signal.signal(signal.SIGALRM, _abandon)
    try:
        signal.setitimer(signal.ITIMER_REAL, 1)
        d = os.open(chemin, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_NOCTTY)
        try:
            if not stat.S_ISREG(os.fstat(d).st_mode):
                return None
            octets = os.read(d, LU_MAX)
        finally:
            os.close(d)
    except (OSError, _Bloque):
        return None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, ancien)
    texte = octets.decode(errors="replace").strip("\0 \n").replace("\0", "\n")
    if "\ufffd" in texte[:200]:  # binaire
        return None
    return masquer_secrets(texte)[:200]


def parcourir(racine: str, prefixe: str):
    """(chemin, genre, droits, uid, majeur, mineur, cible, valeur). Les liens ne sont pas suivis."""
    pile = [(racine, prefixe)]
    while pile:
        reel, virtuel = pile.pop()
        try:
            entrees = list(os.scandir(reel))
        except OSError:
            continue
        for e in entrees:
            chemin = f"{virtuel}/{e.name}"
            try:
                s = e.stat(follow_symlinks=False)
            except OSError:
                continue
            genre = next((g for est, g in _GENRES if est(s.st_mode)), "autre")
            majeur = mineur = cible = valeur = None
            if genre in ("caractere", "bloc"):
                majeur, mineur = os.major(s.st_rdev), os.minor(s.st_rdev)
            elif genre == "lien":
                try:
                    cible = os.readlink(e.path)
                except OSError:
                    pass
            elif genre == "dossier":
                pile.append((e.path, chemin))
            elif genre == "fichier":
                valeur = _valeur(e.path)
            yield chemin, genre, stat.S_IMODE(s.st_mode), s.st_uid, majeur, mineur, cible, valeur


def relever(db, racines: dict | None = None) -> int:
    """racines : {dossier réel: nom virtuel}, pour les tests."""
    try:
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        boot = None
    releve = base.inserer(db, "releve_noyau", {
        "boot_id": boot, "releve_le": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    n = 0
    for reel, virtuel in (racines or {r: r for r in RACINES}).items():
        for ligne in parcourir(reel, virtuel):
            db.execute("INSERT OR REPLACE INTO entree_noyau VALUES (?,?,?,?,?,?,?,?,?)", (releve, *ligne))
            n += 1
            if n >= ENTREES_MAX:
                break
    for table, colonne in (("entree_noyau", "releve_id"), ("releve_noyau", "id")):
        db.execute(f"DELETE FROM {table} WHERE {colonne} NOT IN "
                   "(SELECT id FROM releve_noyau ORDER BY id DESC LIMIT 2)")
    db.commit()
    return releve


def resume(db, releve: int) -> str:
    genres = db.execute("SELECT genre, count(*) FROM entree_noyau WHERE releve_id=? GROUP BY genre ORDER BY 2 DESC",
                        (releve,)).fetchall()
    lus = db.execute("SELECT count(valeur) FROM entree_noyau WHERE releve_id=?", (releve,)).fetchone()[0]
    texte = f"noyau : {sum(n for _, n in genres)} entrées ({', '.join(f'{n} {g}' for g, n in genres)}), {lus} lues"
    precedent = db.execute("SELECT max(id) FROM releve_noyau WHERE id<?", (releve,)).fetchone()[0]
    if precedent:
        # les processus vont et viennent : /proc/N est hors comparaison
        q = ("SELECT count(*) FROM (SELECT chemin, genre, droits, uid FROM entree_noyau WHERE releve_id=? "
             "AND chemin NOT GLOB '/proc/[0-9]*' EXCEPT SELECT chemin, genre, droits, uid FROM entree_noyau "
             "WHERE releve_id=?)")
        texte += (f" ; {db.execute(q, (releve, precedent)).fetchone()[0]} apparues ou modifiées, "
                  f"{db.execute(q, (precedent, releve)).fetchone()[0]} disparues ou anciennes")
    return texte


if __name__ == "__main__":
    if sys.argv[1:]:
        sys.exit(__doc__)
    db = base.ouvrir()
    print(resume(db, relever(db)))
