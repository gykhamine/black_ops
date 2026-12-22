"""Reconnaître un motif dans l'assembleur : python3 -m entrainement.binaires_modeles"""
from __future__ import annotations

import json
import re
from collections import Counter

import numpy as np

from collecte import base

from .datasets_binaires import SORTIE
from .modeles_systeme import MODELES, bibliotheque, entrainer


def lire(nom: str) -> list[dict]:
    return [json.loads(l) for l in (SORTIE / f"{nom}.jsonl").read_text(encoding="utf-8").splitlines()]


def traits(asm: list[str]) -> Counter:
    """Proportion de chaque instruction, et indices de structure."""
    c = Counter()
    for i in asm:
        op, _, args = i.partition(" ")
        if op.startswith("R_X86"):
            c["#relocation"] += 1
            continue
        c[op] += 1
        if op.startswith("j"):
            c["#saut_indirect"] += args.startswith("*")
            m = re.match(r"([0-9a-f]+) <", args)
            c["#saut"] += bool(m)
        if op == "call":
            c["#appel_soi"] += "<f" in args
        c["#octet"] += "BYTE PTR" in args or "(%" in args and op.endswith("b")
    n = max(len(asm), 1)
    return Counter({k: v / n for k, v in c.items()} | {"#longueur": len(asm),
                   "#a_appel_soi": int(c["#appel_soi"] > 0), "#a_indirect": int(c["#saut_indirect"] > 0)})


def construire() -> dict:
    bibliotheque()
    appris, neufs = lire("motifs"), lire("eval/motifs")
    T = [traits(x["assembleur"]) for x in appris]
    mots = sorted(set().union(*T))
    classes = sorted({x["motif"] for x in appris})
    mat = lambda ts: np.array([[float(t[m]) for m in mots] for t in ts])
    X, y = mat(T), np.array([classes.index(x["motif"]) for x in appris])
    Xn = mat([traits(x["assembleur"]) for x in neufs])
    dossier = base.dossier_donnees() / "modeles"
    dossier.mkdir(parents=True, exist_ok=True)
    rapport = {"appris": len(appris), "inedits": len(neufs), "hasard": 1 / len(classes)}
    for nom in MODELES:
        chemin = dossier / f"binaires_motif_{nom}.gy"
        predire = entrainer(nom, X, y, chemin)
        chemin.with_suffix(".gy.json").write_text(json.dumps({"mots": mots, "classes": classes}), encoding="utf-8")
        p = [classes[int(i)] for i in predire(Xn)]
        rapport[nom] = {"exactitude": float(np.mean([a == x["motif"] for a, x in zip(p, neufs)])),
                        "par_motif": {m: sum(a == m == x["motif"] for a, x in zip(p, neufs)) / 4 for m in classes}}
    (base.dossier_donnees() / "rapport_binaires.json").write_text(json.dumps(rapport, indent=1), encoding="utf-8")
    return rapport


if __name__ == "__main__":
    print(json.dumps(construire()))
