"""Administration : paquets, fichiers installés, dépendances et sécurité, via rpm -q (lecture seule).

    python3 -m entrainement.datasets_rpm [--verifier-fichiers]   # second : ajoute rpm -Va (lent)
    python3 -m entrainement.datasets_rpm --chercher /usr/bin/ls

Index complet : donnees/rpm.sqlite3. Exemples : donnees/socle_rpm/ (propres à la machine, à garder privés).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path

from collecte import base

from .datasets_binaires import actions, dynamique

S, F = "\x1f", "\x1e"
SCRIPTS = ("PREIN", "POSTIN", "PREUN", "POSTUN")
FICHIERS_PAR_PAQUET = 20
SCHEMA = """
CREATE TABLE paquet(nom TEXT, nevra TEXT PRIMARY KEY, resume TEXT, installe INTEGER, scripts TEXT);
CREATE TABLE fichier(nevra TEXT, chemin TEXT, mode INTEGER, proprietaire TEXT, groupe TEXT, drapeaux TEXT, capacites TEXT);
CREATE TABLE besoin(nevra TEXT, nom TEXT);
CREATE TABLE fourni(nevra TEXT, nom TEXT);
CREATE INDEX i_chemin ON fichier(chemin);
CREATE INDEX i_fourni ON fourni(nom);
"""


def rpm(*args: str) -> str:
    r = subprocess.run(["rpm", *args], capture_output=True, text=True, errors="replace", timeout=3600)
    if r.returncode and not args[0].startswith("-V"):  # rpm -V rend 1 quand il trouve un écart
        raise RuntimeError(f"rpm {args[0]} : {r.stderr.strip()[:300]}")
    return r.stdout


def interroger(format_: str) -> list[list[str]]:
    return [l.split(S) for l in rpm("-qa", "--qf", format_).split(F) if l.strip()]


def indexer(chemin: Path) -> sqlite3.Connection:
    chemin.unlink(missing_ok=True)
    db = sqlite3.connect(chemin)
    db.executescript(SCHEMA)
    champs = ["NAME", "NEVRA", "SUMMARY", "INSTALLTIME", *SCRIPTS]
    for nom, nevra, resume, date, *scripts in interroger(S.join("%{" + c + "}" for c in champs) + F):
        presents = [s for s, texte in zip(SCRIPTS, scripts) if texte != "(none)"]
        db.execute("INSERT OR REPLACE INTO paquet VALUES(?,?,?,?,?)", (nom, nevra, resume, int(date), ",".join(presents)))
    tags = ["=NEVRA", "FILENAMES", "FILEMODES", "FILEUSERNAME", "FILEGROUPNAME", "FILEFLAGS:fflags", "FILECAPS"]
    for ligne in interroger("[" + S.join("%{" + t + "}" for t in tags) + F + "]"):
        if len(ligne) == 7 and ligne[1].startswith("/"):  # paquet sans fichier : « (none) »
            nevra, f, mode, u, g, drapeaux, cap = ligne
            db.execute("INSERT INTO fichier VALUES(?,?,?,?,?,?,?)",
                       (nevra.strip(), f, int(mode), u, g, drapeaux, "" if cap == "(none)" else cap))
    for table, tag in (("besoin", "REQUIRENAME"), ("fourni", "PROVIDENAME")):
        db.executemany(f"INSERT INTO {table} VALUES(?,?)",
                       [(a.strip(), b) for a, b in interroger("[%{=NEVRA}" + S + "%{" + tag + "}" + F + "]")])
    db.commit()
    return db


def risques(chemin: str, mode: int, capacites: str) -> list[str]:
    r = []
    if stat.S_ISREG(mode) and mode & stat.S_ISUID:
        r.append("setuid")
    if stat.S_ISREG(mode) and mode & stat.S_ISGID:
        r.append("setgid")
    if not stat.S_ISLNK(mode) and mode & stat.S_IWOTH and not mode & stat.S_ISVTX:
        r.append("ecriture_pour_tous")
    if capacites.strip("= "):
        r.append("capacites")
    for motif, nom in ((r"/systemd/(system|user)/.+\.(service|socket|timer)$", "unite_systemd"),
                       (r"^/etc/sudoers", "sudoers"), (r"/polkit-1/", "polkit"), (r"^/etc/pam\.d/", "pam")):
        if re.search(motif, chemin):
            r.append(nom)
    return r


def dependances(db, nevra: str) -> tuple[list[str], list[str]]:
    """Paquets qui satisfont les besoins, et besoins non résolus (conditions « or », rpmlib...)."""
    paquets, restes = set(), []
    for (besoin,) in db.execute("SELECT DISTINCT nom FROM besoin WHERE nevra=?", (nevra,)).fetchall():
        trouves = [x for (x,) in db.execute("SELECT nevra FROM fourni WHERE nom=? UNION SELECT nevra FROM fichier "
                                            "WHERE chemin=?", (besoin, besoin))]
        if trouves:
            paquets.update(trouves)
        else:
            restes.append(besoin)
    return sorted(paquets - {nevra}), sorted(restes)


def ecarts(sortie: str) -> list[dict]:
    """Lignes de rpm -V -> ce qui a changé depuis l'installation."""
    sens = {"S": "taille", "M": "mode", "5": "contenu", "D": "périphérique", "L": "lien", "U": "propriétaire",
            "G": "groupe", "T": "date", "P": "capacités"}
    r = []
    for l in sortie.splitlines():
        if m := re.match(r"(missing|[SM5DLUGTP.?]{8,9})\s+(?:([cdglr])\s+)?(/.*?)(?: \(.*\))?$", l):
            r.append({"chemin": m[3], "configuration": m[2] == "c", "ligne": l,
                      "changements": ["absent"] if m[1] == "missing" else [sens[c] for c in m[1] if c in sens]})
    return r


def generer(db, verifier_fichiers: bool = False) -> dict[str, list]:
    lots: dict[str, list] = {}

    def ajouter(famille, cle, **champs):
        h = int(hashlib.sha256(cle.encode()).hexdigest(), 16)  # séparation par paquet
        ex = hashlib.sha256(json.dumps([famille, champs], sort_keys=True).encode()).hexdigest()[:12]
        lots.setdefault(f"eval/{famille}" if h % 10 < 2 else famille, []).append({"ex": ex, "source": cle, **champs})

    for nom, nevra, resume, scripts in db.execute("SELECT nom, nevra, resume, scripts FROM paquet").fetchall():
        fichiers = db.execute("SELECT chemin, mode, proprietaire, groupe, drapeaux, capacites FROM fichier "
                              "WHERE nevra=?", (nevra,)).fetchall()
        deps, restes = dependances(db, nevra)
        sensibles = [(f, risques(f, m, c)) for f, m, _, _, _, c in fichiers if risques(f, m, c)]
        ajouter("paquets", nevra, tache="decrire_paquet", paquet=nevra, resume=resume, depend_de=deps,
                non_resolus=restes, nb_fichiers=len(fichiers), scripts=scripts.split(",") if scripts else [])
        ajouter("securite", nevra, tache="revue_securite", paquet=nevra,
                entree={"fichiers": [f for f, *_ in fichiers][:200], "scripts": scripts},
                sortie={f: r for f, r in sensibles})
        for question, args in (("Quels fichiers ce paquet installe-t-il ?", ["-ql", nom]),
                               ("De quoi ce paquet a-t-il besoin ?", ["-qR", nom]),
                               ("Quels sont ses fichiers de configuration ?", ["-qc", nom])):
            ajouter("commandes", nevra, tache="interroger_rpm", question=question, paquet=nom,
                    commande=["rpm", *args])
        choisis = sorted(fichiers, key=lambda x: (not risques(x[0], x[1], x[5]), x[0]))[:FICHIERS_PAR_PAQUET]
        for f, mode, u, g, drapeaux, cap in choisis:
            champs = {"chemin": f, "paquet": nevra, "mode": stat.filemode(mode), "proprietaire": f"{u}:{g}",
                      "configuration": "c" in drapeaux, "risques": risques(f, mode, cap)}
            p = Path(f)
            if stat.S_ISREG(mode) and re.search(r"/s?bin/|\.so(\.|$)", f) and p.is_file():
                try:
                    if p.open("rb").read(4) == b"\x7fELF":
                        d = dynamique(f)
                        champs |= {"bibliotheques": d["besoins"], "actions_possibles": actions(d["importes"])}
                except OSError:
                    pass  # fichier réservé à root : la fiche reste sans détails binaires
            ajouter("fichiers", nevra, tache="decrire_fichier", **champs)
    if verifier_fichiers:
        for e in ecarts(rpm("-Va", "--nomtime")):
            ajouter("integrite", e["chemin"], tache="lire_verification", **e)
    return lots


def chercher(chemin: str) -> list[str]:
    db = sqlite3.connect(base.dossier_donnees() / "rpm.sqlite3")
    return [x for (x,) in db.execute("SELECT nevra FROM fichier WHERE chemin=?", (chemin,))]


def main(args: list[str]) -> None:
    if args[:1] == ["--chercher"]:
        print("\n".join(chercher(args[1])) or "aucun paquet ne possède ce fichier")
        return
    if not shutil.which("rpm"):
        sys.exit("rpm absent : à lancer sur la machine Fedora")
    db = indexer(base.dossier_donnees() / "rpm.sqlite3")
    sortie = base.dossier_donnees() / "socle_rpm"
    shutil.rmtree(sortie, ignore_errors=True)
    for nom, lignes in sorted(generer(db, "--verifier-fichiers" in args).items()):
        (sortie / nom).parent.mkdir(parents=True, exist_ok=True)
        (sortie / f"{nom}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes),
                                             encoding="utf-8")
        print(f"{nom} : {len(lignes)}")


if __name__ == "__main__":
    main(sys.argv[1:])
