"""Validation humaine des résultats d'usage avant qu'ils entrent dans un dataset.

    python3 -m entrainement.usage              # ce qui attend
    python3 -m entrainement.usage oui ID [...]  # la commande répond bien à la demande
    python3 -m entrainement.usage non ID [...]
"""
from __future__ import annotations

import ast
import json
import os
import shlex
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


def action_de(commande: str) -> str | None:
    """L'action d'une commande faite d'un seul appel, comme Black Ops les écrit."""
    try:
        _, option, code = shlex.split(commande)
        corps = [n for n in ast.parse(code).body if not isinstance(n, (ast.Import, ast.ImportFrom))]
        appel = corps[0].value
        if option != "-c" or len(corps) != 1:
            return None
        if getattr(appel.func, "id", "") == "print":
            appel = appel.args[0]
        cible = ast.unparse(appel.func)
    except (ValueError, SyntaxError, IndexError, AttributeError):
        return None
    if cible.startswith("pathlib.Path("):
        cible = "pathlib.Path." + appel.func.attr
    return f"py:{cible}"


def apprendre(identifiants: list[str], valide: bool) -> int:
    """Le jugement devient un exemple étiqueté (oui) ou revient dans la file à étiqueter (non)."""
    from . import apprendre_demandes as file
    from . import modele_demande
    from moteur.systeme import etapes, servibles

    appris = 0
    for r in (r for r in lignes() if r["id"] in identifiants and len(etapes(r["demande"])) == 1):
        if not valide:
            file._ajouter("non_servies.jsonl", {"client": r["client"], "canal": "agent",
                                                "motif": "demande_non_reconnue", "demande": r["demande"]})
            continue
        action, phrase = action_de(r["commande"]), file.gabarit(r["demande"])
        connus = modele_demande.exemples()
        if action in servibles() and phrase not in {e["phrase"] for e in connus}:
            jeu = "test" if sum(e["action"] == action for e in connus) % 3 == 2 else "train"
            file._ajouter("exemples_demandes.jsonl", {"phrase": phrase, "action": action, "jeu": jeu})
            appris += 1
    return appris


if __name__ == "__main__":
    if not sys.argv[1:]:
        for r in en_attente():
            # repr : le texte rendu ne peut pas piloter le terminal
            print(f"{r['id']}  {r['issue']}\n  demande  {r['demande']!r}\n  commande {r['commande']!r}"
                  f"\n  résultat {r['resultat'][:200]!r}")
    elif sys.argv[1] in ("oui", "non") and sys.argv[2:]:
        valider(sys.argv[2:], sys.argv[1] == "oui")
        print(f"{apprendre(sys.argv[2:], sys.argv[1] == 'oui')} exemple(s) ajouté(s)")
    else:
        sys.exit(__doc__)
