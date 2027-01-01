"""Validation humaine des résultats d'usage avant qu'ils entrent dans un dataset.

    python3 -m entrainement.usage              # ce qui attend
    python3 -m entrainement.usage oui ID [...]  # la commande répond bien à la demande
    python3 -m entrainement.usage non ID [...]
"""
from __future__ import annotations

import json
import os
import sys

from collecte import base, catalogue_geant as cat


def validations() -> dict[str, bool]:
    """Le dernier avis l'emporte."""
    return {v["id"]: v["valide"] for v in cat._lire_lignes(base.dossier_donnees() / "validations.jsonl")}


def lignes() -> list[dict]:
    return [r for r in cat._lire_lignes(base.dossier_donnees() / "resultats.jsonl")
            if r.get("id") and r.get("de_blackops")]


def en_attente() -> list[dict]:
    avis = validations()
    return [r for r in lignes() if r["id"] not in avis]


def valider(identifiants: list[str], valide: bool) -> None:
    inconnus = set(identifiants) - {r["id"] for r in lignes()}
    if inconnus:
        raise ValueError("identifiant inconnu : " + ", ".join(sorted(inconnus)))
    chemin = base.dossier_donnees() / "validations.jsonl"
    with os.fdopen(os.open(chemin, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as f:
        f.write("".join(json.dumps({"id": i, "valide": valide}) + "\n" for i in identifiants))


if __name__ == "__main__":
    if not sys.argv[1:]:
        for r in en_attente():
            # repr : le texte rendu ne peut pas piloter le terminal
            print(f"{r['id']}  {r['issue']}\n  demande  {r['demande']!r}\n  commande {r['commande']!r}"
                  f"\n  résultat {r['resultat'][:200]!r}")
    elif sys.argv[1] in ("oui", "non") and sys.argv[2:]:
        valider(sys.argv[2:], sys.argv[1] == "oui")
    else:
        sys.exit(__doc__)
