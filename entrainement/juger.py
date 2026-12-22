"""Mesures et comparaison à la référence à règles."""
from __future__ import annotations

import json

import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score


def regles(cadre) -> list[str]:
    """La référence : signature, type des arguments, existence, droits."""
    sorties = []
    for r in cadre.to_dict("records"):
        args = json.loads(r["args_json"])
        effets = r["effets"].split(",")
        if r["nb_requis_manquants"] > 0:
            s = "parametre_manquant"
        elif r["nb_args_inconnus"] > 0:
            s = "parametre_invalide"
        elif any(isinstance(v, (int, float, list, dict)) and not isinstance(v, bool)
                 for k, v in args.items() if k not in ("options", "chemins")):
            s = "mauvais_type"
        elif r["source_existe"] == 0:
            s = "ressource_absente"
        elif r["parent_ecrivable"] == 0 and r["uid"] != 0 and set(effets) & {"ecrit", "supprime"}:
            s = "refus_permission"
        elif r["dest_existe"] == 1:
            s = "existe_deja"
        else:
            s = "succes"
        sorties.append(s)
    return sorties


def mesurer(y, p, modules) -> dict:
    p = p.astype(str)
    y = y.astype(str)
    classes = sorted(set(y) | set(p))
    return {
        "exactitude": float(accuracy_score(y, p)),
        "f1_macro": float(f1_score(y, p, labels=sorted(set(y)), average="macro", zero_division=0)),
        "f1_par_classe": dict(zip(classes, map(float, f1_score(y, p, labels=classes, average=None, zero_division=0)))),
        "classes": classes,
        "confusion": confusion_matrix(y, p, labels=classes).tolist(),
        "par_module": {str(m): float(np.mean(p[modules == m] == y[modules == m])) for m in np.unique(modules)},
    }


def bat_la_reference(modele: dict, reference: dict) -> bool:
    """Strictement meilleur en F1 macro, sans perdre en exactitude."""
    return modele["f1_macro"] > reference["f1_macro"] and modele["exactitude"] >= reference["exactitude"]


def texte(r: dict) -> str:
    lignes = [f"{r['essais']} essais, modules mis à part : {', '.join(r['modules'])}"]
    for nom, m in r["mesures"].items():
        latence = f"  p95 {m['latence_p95_ms']:.1f} ms" if "latence_p95_ms" in m else ""
        lignes.append(f"  {nom:9} exactitude {m['exactitude']:.1%}  F1 macro {m['f1_macro']:.3f}{latence}")
    etat = "activé" if r["active"] else "activable (--activer)" if r["activable"] else "NON activé : ne bat pas les règles"
    lignes.append(f"meilleur : {r['meilleur']}, {r['taille_octets']} octets -> {etat}")
    return "\n".join(lignes)
