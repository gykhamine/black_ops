"""Base SQLite : ouvrir, insérer, exporter (README_PLAN.md, étape 1)."""
from __future__ import annotations

import hashlib
import os
import platform
import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SCHEMA = Path(__file__).with_name("schema.sql")
TABLES = ("action", "parametre", "appel", "contexte", "essai", "journal", "arbre",
          "releve_services", "service", "service_lien", "service_journal", "proposition",
          "releve_reseau", "sonde_reseau", "element_reseau",
          "releve_config", "fichier_config", "reglage", "episode",
          "releve_var", "dossier_var", "evenement_var",
          "releve_noyau", "entree_noyau",
          "element_gnome", "essai_gnome")


def dossier_donnees() -> Path:
    d = Path(os.environ.get("BLACKOPS_DONNEES") or RACINE / "donnees")
    d.mkdir(parents=True, exist_ok=True)
    d.chmod(0o700)  # la base décrit toute la machine : pour son seul utilisateur
    _rendre(d)
    return d


def _rendre(chemin: Path) -> None:
    """Sous sudo, les données restent à l'utilisateur et non à root."""
    if os.geteuid() == 0 and os.environ.get("SUDO_UID"):
        os.chown(chemin, int(os.environ["SUDO_UID"]), int(os.environ.get("SUDO_GID", -1)))


def ouvrir(chemin=None) -> sqlite3.Connection:
    chemin = Path(chemin or dossier_donnees() / "observations.sqlite3")
    db = sqlite3.connect(chemin)
    chemin.chmod(0o600)
    _rendre(chemin)
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    return db


def env_hash() -> str:
    """Environnement d'observation : Python + distribution."""
    try:
        os_release = Path("/etc/os-release").read_text(encoding="utf-8")
    except OSError:
        os_release = platform.system()
    return hashlib.sha256((sys.version + os_release).encode()).hexdigest()[:16]


def inserer(db, table: str, ligne: dict) -> int:
    if table not in TABLES:
        raise ValueError(table)
    colonnes = ",".join(ligne)
    marques = ",".join("?" * len(ligne))
    return db.execute(f"INSERT OR REPLACE INTO {table} ({colonnes}) VALUES ({marques})",
                      tuple(ligne.values())).lastrowid


def exporter(db, dossier=None, excel: bool = False) -> list[Path]:
    """Exports de relecture uniquement : jamais relus pour entraîner."""
    import pandas as pd
    dossier = Path(dossier or dossier_donnees() / "exports")
    dossier.mkdir(parents=True, exist_ok=True)
    sorties, cadres = [], {}
    for table in TABLES:
        cadres[table] = pd.read_sql_query(f"SELECT * FROM {table}", db)
        sorties.append(dossier / f"{table}.csv")
        cadres[table].to_csv(sorties[-1], index=False)
    if excel:  # demande openpyxl
        sorties.append(dossier / "observations.xlsx")
        with pd.ExcelWriter(sorties[-1]) as w:
            for table, cadre in cadres.items():
                cadre.to_excel(w, sheet_name=table, index=False)
    return sorties


if __name__ == "__main__":
    for f in exporter(ouvrir(), excel="--excel" in sys.argv):
        print(f)
