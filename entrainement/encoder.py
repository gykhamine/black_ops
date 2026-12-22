"""Tables -> matrices numériques. Uniquement ce qui est connu AVANT l'exécution."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

INTERDITES = {"exception", "stderr", "code_retour", "delta_etat", "duree_ms", "issue"}
COLONNES = ("nb_requis_manquants", "nb_args_inconnus", "source_existe", "source_type", "dest_existe",
            "parent_ecrivable")
EFFETS = ("lit", "ecrit", "supprime", "reseau", "droits")
TYPES_ARGS = ("str", "int", "float", "bool", "list", "dict")


def lire(db) -> pd.DataFrame:
    """Une ligne par essai. La cible et le module servent à évaluer, pas d'entrées."""
    return pd.read_sql_query(
        "SELECT a.module, a.nom, a.effets, e.scenario, e.args_json, " +
        ", ".join(f"e.{c}" for c in COLONNES) +
        ", c.uid, c.selinux, e.issue FROM essai e JOIN action a ON a.id=e.action_id "
        "LEFT JOIN contexte c ON c.id=e.contexte_id ORDER BY e.action_id, e.scenario", db)


def table_codage(cadre: pd.DataFrame) -> dict:
    return {c: sorted(map(str, cadre[c].dropna().unique())) for c in ("nom", "source_type", "selinux")}


def encoder(cadre: pd.DataFrame, codage: dict):
    """Retourne (X, noms des colonnes). Une valeur inconnue vaut -1."""
    assert not INTERDITES & set(COLONNES)
    lignes = []
    for r in cadre.to_dict("records"):
        args = json.loads(r["args_json"])
        x = {c: -1.0 if pd.isna(r[c]) else float(r[c]) for c in COLONNES if c != "source_type"}
        for c in ("nom", "source_type", "selinux"):
            x[c] = float(codage[c].index(str(r[c]))) if str(r[c]) in codage[c] else -1.0
        x["root"] = float(r["uid"] == 0)
        for e in EFFETS:
            x[f"effet_{e}"] = float(e in r["effets"].split(","))
        for t in TYPES_ARGS:
            x[f"args_{t}"] = float(sum(type(v).__name__ == t for v in args.values()))
        x["nb_args"] = float(len(args))
        lignes.append(x)
    X = pd.DataFrame(lignes)
    return X.to_numpy(dtype=np.float64), list(X.columns)
