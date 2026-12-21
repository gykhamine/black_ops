"""Inventaire RPM + pip (section 12.2)."""
from __future__ import annotations

import sqlite3
import subprocess
from pathlib import Path

REQUETES = {
    "paquet":  "%{NAME}\t%{VERSION}-%{RELEASE}\t%{INSTALLTIME}\n",
    "fichier": "[%{FILENAMES}\t%{=NAME}\t%{FILEFLAGS:fflags}\n]",
}


def construire(sortie) -> str:
    sortie = Path(sortie)
    partiel = sortie.with_suffix(".partiel")
    partiel.unlink(missing_ok=True)
    db = sqlite3.connect(partiel)
    db.executescript(
        "CREATE TABLE paquet(nom, version, installe);"
        "CREATE TABLE fichier(chemin, paquet, role);"
    )
    for table, fmt in REQUETES.items():
        r = subprocess.run(
            ["rpm", "-qa", "--qf", fmt], capture_output=True, text=True,
            errors="replace", timeout=300,
        )
        if r.returncode:
            raise RuntimeError(r.stderr[-500:])
        db.executemany(
            f"INSERT INTO {table} VALUES (?,?,?)",
            (l.split("\t") for l in r.stdout.splitlines() if l),
        )
    db.execute("CREATE INDEX i_chemin ON fichier(chemin)")
    db.commit()
    db.close()
    partiel.replace(sortie)
    return str(sortie)
