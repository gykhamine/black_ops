"""Fermer la boucle : une personne juge les propositions, la suivante en tient compte aussitôt.

    python3 -m entrainement.boucle                   # à juger
    python3 -m entrainement.boucle oui ID [...]      # bonne cible
    python3 -m entrainement.boucle non ID [...]      # mauvaise cible : écartée
    python3 -m entrainement.boucle corriger ID SOURCE   # mauvaise ; la bonne est SOURCE
    python3 -m entrainement.boucle sources ID        # sources possibles pour cette demande
"""
from __future__ import annotations

import sys

from moteur import cibles_agent, memoire


def a_juger() -> list[dict]:
    """La dernière proposition approchée de chaque demande, sans avis d'une personne."""
    dernieres = {(e["cle"], e["entree"]): e for e in memoire.episodes()}
    return [e for e in dernieres.values() if not e["exacte"] and e["issue"] not in ("juste", "faux")]


def _episode(identifiant: str) -> dict:
    e = next((e for e in memoire.episodes() if e["id"] == identifiant), None)
    if e is None:
        raise ValueError(f"identifiant inconnu : {identifiant}")
    return e


def sources(identifiant: str) -> list[str]:
    return sorted({f[4] for f in cibles_agent._fiches(cibles_agent.CANAUX[_episode(identifiant)["entree"]])})


def corriger(identifiant: str, source: str) -> None:
    e = _episode(identifiant)
    if source not in sources(identifiant):
        raise ValueError(f"source inconnue : {source}")
    memoire.juger(identifiant, "faux")
    bonne = memoire.proposer(e["client"], e["cle"], e["entree"], e["demande"], source, True)
    memoire.juger(bonne, "juste")


def main(args: list[str]) -> int:
    try:
        match args:
            case []:
                for e in a_juger():
                    print(f"{e['id']}  {e['issue'] or 'sans retour'}  {e['demande']!r} -> {e['source']}")
            case ["oui" | "non" as avis, *ids] if ids:
                for i in ids:
                    memoire.juger(_episode(i)["id"], "juste" if avis == "oui" else "faux")
            case ["corriger", identifiant, source]:
                corriger(identifiant, source)
            case ["sources", identifiant]:
                print("\n".join(sources(identifiant)))
            case _:
                print(__doc__)
                return 1
    except ValueError as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
