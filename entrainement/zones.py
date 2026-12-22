"""Une zone, un modèle : apprendre ce qui est habituel dans la machine observée.

    python3 -m entrainement.zones              relève configuration et services, puis entraîne
    python3 -m entrainement.zones --sans-releve

IsolationForest (agentgy-lib), sans étiquettes : il désigne ce qui sort de l'ordinaire,
pas ce qui est en panne. Aucune valeur secrète n'entre dans les caractéristiques.
"""
from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from collecte import base, configuration, reseau, services

from .modeles_systeme import bibliotheque

MINIMUM = 50  # en dessous, « habituel » ne veut rien dire
ETATS = ("en_cours", "termine", "dormant", "arrete", "en_redemarrage", "en_echec", "masque", "introuvable")


def _config(db):
    releve = db.execute("SELECT max(id) FROM releve_config").fetchone()[0]
    lignes = db.execute(
        "SELECT f.chemin, f.droits, f.uid, f.gid, f.taille, f.statut, "
        "(SELECT count(*) FROM reglage r WHERE r.empreinte=f.empreinte) "
        "FROM fichier_config f WHERE f.releve_id=? AND f.statut<>'lien' ORDER BY f.chemin", (releve,)).fetchall()
    dossiers = Counter(os.path.dirname(l[0]) for l in lignes)
    memes = Counter((os.path.dirname(l[0]), l[1], l[2]) for l in lignes)
    noms, X = [], []
    for chemin, droits, uid, gid, taille, statut, n in lignes:
        dossier = os.path.dirname(chemin)
        noms.append(chemin)
        X.append(vecteur_fichier(chemin, droits, uid, gid, taille, statut, n,
                                 memes[dossier, droits, uid] / dossiers[dossier]))
    return noms, np.array(X, dtype=np.float64)


def vecteur_fichier(chemin, droits, uid, gid, taille, statut, reglages, part_semblable):
    return [droits[8] == "w", droits[5] == "w", droits[3] in "sS", droits[6] in "sS", "x" in droits[1:],
            uid != 0, gid != 0, np.log1p(taille), np.log1p(reglages), chemin.count("/"),
            statut == "secret", statut == "binaire", part_semblable]


def _services(db):
    """Toute l'histoire ; on ne signale que le dernier relevé."""
    lignes = db.execute(
        "SELECT releve_id, nom, etat, nrestarts, redemarre, memoire_octets, code_sortie, politique_restart "
        "FROM service ORDER BY releve_id, nom").fetchall()
    dernier = max((l[0] for l in lignes), default=None)
    noms, X = [], []
    for releve, nom, etat, n, redemarre, memoire, code, politique in lignes:
        noms.append(nom if releve == dernier else None)
        X.append([etat == e for e in ETATS] + [np.log1p(n or 0), redemarre, np.log1p(memoire or 0),
                                               bool(code), (politique or "no") != "no"])
    return noms, np.array(X, dtype=np.float64)


def _reseau(db):
    """Une ligne par relevé : combien d'éléments par sonde."""
    releves = [r[0] for r in db.execute("SELECT id FROM releve_reseau ORDER BY id")]
    compte = {(r, s): n for r, s, n in db.execute(
        "SELECT releve_id, sonde, count(*) FROM element_reseau GROUP BY releve_id, sonde")}
    sondes = sorted({s for _, s in compte} - reseau.VOLATILES)
    X = [[compte.get((r, s), 0) for s in sondes] for r in releves]
    noms = [f"relevé {r}" if r == releves[-1] else None for r in releves]
    return noms, np.array(X, dtype=np.float64)


def _journaux(db):
    releve = db.execute("SELECT max(id) FROM releve_var").fetchone()[0]
    lignes = db.execute("SELECT source, gabarit, priorite, nombre FROM evenement_var WHERE releve_id=? "
                        "ORDER BY source, gabarit", (releve,)).fetchall()
    total = Counter()
    for source, _, _, n in lignes:
        total[source] += n
    noms = [f"{s} : {g}" for s, g, _, _ in lignes]
    X = [[np.log1p(n), 7 if p is None else p, p is None, len(g), len(g.split()), np.log1p(total[s]), n / total[s]]
         for s, g, p, n in lignes]
    return noms, np.array(X, dtype=np.float64)


def _var(db):
    releve = db.execute("SELECT max(id) FROM releve_var").fetchone()[0]
    lignes = db.execute("SELECT chemin, fichiers, octets, ouverts_a_tous, setuid, refus, age_jours "
                        "FROM dossier_var WHERE releve_id=? ORDER BY chemin", (releve,)).fetchall()
    X = [[np.log1p(f), np.log1p(o), np.log1p(a), np.log1p(su), r > 0, c.count("/"), np.log1p(age)]
         for c, f, o, a, su, r, age in lignes]
    return [l[0] for l in lignes], np.array(X, dtype=np.float64)


def _noyau(db):
    releve = db.execute("SELECT max(id) FROM releve_noyau").fetchone()[0]
    lignes = db.execute("SELECT chemin, genre, droits, uid, majeur, valeur FROM entree_noyau WHERE releve_id=? "
                        "ORDER BY chemin", (releve,)).fetchall()
    memes = Counter((os.path.dirname(c), g, d) for c, g, d, *_ in lignes)
    dossiers = Counter(os.path.dirname(l[0]) for l in lignes)
    genres = ("fichier", "dossier", "lien", "caractere", "bloc", "socket", "tube")
    X = []
    for c, g, d, uid, majeur, valeur in lignes:
        nombre = (valeur or "").isdigit()
        X.append([g == k for k in genres] + [bool(d & 0o002), bool(d & 0o020), bool(d & 0o6000), uid != 0,
                  c.count("/"), np.log1p(majeur or 0), nombre, np.log1p(float(valeur[:18])) if nombre else 0,
                  memes[os.path.dirname(c), g, d] / dossiers[os.path.dirname(c)]])
    return [l[0] for l in lignes], np.array(X, dtype=np.float64)


ZONES = {"noyau": _noyau, "configuration": _config, "services": _services, "reseau": _reseau, "journaux": _journaux, "var": _var}


def entrainer_zone(db, zone: str) -> dict:
    noms, X = ZONES[zone](db)
    if len(X) < MINIMUM or not len(X[0]):
        return {"entrainee": False, "exemples": len(X), "requis": MINIMUM}
    lib = bibliotheque()
    from IA.train import sklearn_nonsup
    dossier = base.dossier_donnees() / "modeles"
    dossier.mkdir(exist_ok=True)
    chemin = dossier / f"anomalie_{zone}.gy"
    sklearn_nonsup.train_sklearn_isoforest(X, n_estimators=200, contamination=0.02, save_path=str(chemin),
                                           forme="droite")
    modele, _, _ = lib._gy_to_sklearn(str(chemin))
    marques, scores = np.asarray(modele.predict(X)).T  # 1 = anomalie ; score : plus haut, plus rare
    ordre = np.argsort(-scores)
    return {"entrainee": True, "exemples": len(X), "taille_octets": chemin.stat().st_size, "modele": modele,
            "inhabituels": [noms[i] for i in ordre if marques[i] == 1 and noms[i]]}


def controle_configuration(modele, X) -> dict:
    """Fautes injectées dans des copies des lignes : combien sont vues ?"""
    rng = np.random.default_rng(0)
    sains = X[rng.choice(len(X), min(200, len(X)), replace=False)].copy()
    fautes = sains.copy()
    fautes[:, 0] = 1   # modifiable par tous
    fautes[:, 2] = 1   # setuid
    fautes[:, 4] = 1   # exécutable
    fautes[:, 5] = 1   # n'appartient pas à root
    fautes[:, 12] = 0  # différent de ses voisins
    signales = lambda M: float(np.mean(np.asarray(modele.predict(M))[:, 0] == 1))
    return {"fautes_vues": signales(fautes), "fausses_alertes": signales(sains)}


def main(releve: bool = True) -> int:
    db = base.ouvrir()
    if releve:
        configuration.relever(db)
        reseau.relever(db)
        try:
            services.relever(db)
        except services.SystemdIndisponible as e:
            print(f"services non relevés : {e}")
    for zone in ZONES:
        r = entrainer_zone(db, zone)
        if not r["entrainee"]:
            print(f"{zone} : NON entraînée ({r['exemples']} exemples, {r['requis']} requis)")
            continue
        print(f"{zone} : {r['exemples']} exemples, {r['taille_octets']} octets, "
              f"{len(r['inhabituels'])} inhabituel(s)")
        for nom in r["inhabituels"]:
            print(f"    {nom}")
        if zone == "configuration":
            c = controle_configuration(r["modele"], ZONES[zone](db)[1])
            print(f"  contrôle : {c['fautes_vues']:.0%} des fautes injectées vues, "
                  f"{c['fausses_alertes']:.0%} de fausses alertes")
    return 0


if __name__ == "__main__":
    sys.exit(main("--sans-releve" not in sys.argv))
