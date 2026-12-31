"""« L'appel va-t-il réussir ? » consulté avant de rendre le code. Rien n'est exécuté.

Refus seulement si le modèle ACTIF et les règles annoncent le même échec : à environ
70 % d'exactitude, le modèle seul refuserait trop d'appels corrects.
"""
from __future__ import annotations

import json
import os
import sqlite3

from collecte import base, scenarios


def _observer(params: dict, args: dict) -> dict:
    """Mêmes colonnes que collecte/executer.py, sur la machine de Black Ops."""
    source = next((n for n, r in params.items() if r in ("fichier", "dossier", "zip", "tar", "commande")), None)
    dest = next((n for n, r in params.items() if r == "nouveau"), None)
    s, d = args.get(source), args.get(dest)
    r = {"source_existe": None, "source_type": None, "dest_existe": None, "parent_ecrivable": None}
    if s is not None and params[source] != "commande":
        r["source_existe"] = int(os.path.exists(s))
        r["source_type"] = "dossier" if os.path.isdir(s) else "fichier" if os.path.isfile(s) else "absent"
    if d is not None:
        r["dest_existe"] = int(os.path.exists(d))
    cible = d if d is not None else s
    if cible is not None and not (dest is None and params.get(source) == "commande"):
        parent = os.path.dirname(os.path.abspath(cible))
        while not os.path.isdir(parent):
            parent = os.path.dirname(parent)
        r["parent_ecrivable"] = int(os.access(parent, os.W_OK))
    return r


def _selinux():
    try:
        db = base.ouvrir()
        try:
            ligne = db.execute("SELECT selinux FROM contexte ORDER BY id DESC LIMIT 1").fetchone()
        finally:
            db.close()
    except (OSError, sqlite3.Error):
        return None
    return ligne[0] if ligne else None


def echec_prevu(action_id: str, args: dict) -> str | None:
    """Nom de l'échec annoncé, ou None (succès, doute, pas de modèle, chemin inobservable)."""
    chemin = base.dossier_donnees() / "modeles" / "issue_actif.gy"
    if not chemin.exists():
        return None
    module, _, nom = action_id[3:].partition(".")
    params = scenarios.ACTIONS[module][nom]["params"]
    # Un chemin relatif dépend du dossier du client, que le serveur ne connaît pas.
    if any(params[n] not in ("commande", "texte") and not os.path.isabs(v) for n, v in args.items()):
        return None
    import pandas as pd
    from entrainement import encoder, juger
    from entrainement.modeles_systeme import bibliotheque

    meta = json.loads(chemin.with_name(chemin.name + ".codage.json").read_text(encoding="utf-8"))
    cadre = pd.DataFrame([{
        "module": module, "nom": nom, "effets": scenarios.effets(action_id),
        "args_json": json.dumps(args), "nb_requis_manquants": 0, "nb_args_inconnus": 0,
        "uid": os.geteuid(), "selinux": _selinux(), **_observer(params, args)}])
    X, colonnes = encoder.encoder(cadre, meta["codage"])
    if colonnes != meta["colonnes"]:
        return None
    clf, _, _ = bibliotheque()._gy_to_sklearn(str(chemin))
    prevu = meta["classes"][int(clf.predict(X)[0])]
    return prevu if prevu != "succes" and juger.regles(cadre) == [prevu] else None
