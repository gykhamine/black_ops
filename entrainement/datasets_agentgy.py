"""Datasets agent : python3 -m entrainement.datasets_agentgy [dossier_source]

Même méthode que datasets_serena, sur les modules repris d'Agentgy (agentgy-lib).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from entrainement.datasets_serena import capacites, ecrire, est_eval
from introspection.serena.capacites import RACINE

DOSSIER = RACINE / "socle" / "agentgy"


def _agent(objet):
    """Préfixe les identifiants 'agentgy:' au lieu de 'serena:'."""
    texte = json.dumps(objet, ensure_ascii=False)
    return json.loads(texte.replace('"serena:', '"agentgy:').replace('"serena_capacites"', '"agentgy_capacites"')
                      .replace('"domaine": "serena"', '"domaine": "agentgy"'))


def construire(dossier: Path):
    lignes, fiches, illisibles = capacites(dossier)
    lignes, fiches = _agent(lignes), _agent(fiches)
    (RACINE / "catalogue" / "agentgy_capacites.jsonl").write_text(
        "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in fiches), encoding="utf-8")
    print(f"catalogue/agentgy_capacites.jsonl : {len(fiches)} fiches, {len(illisibles)} fichiers illisibles {illisibles}")
    ecrire(DOSSIER / "capacites.jsonl", [l for l in lignes if not est_eval(l["source"])])
    ecrire(DOSSIER / "eval" / "capacites.jsonl", [l for l in lignes if est_eval(l["source"])])


if __name__ == "__main__":
    construire(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else RACINE / "agentgy-lib")
