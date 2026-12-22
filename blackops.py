"""Vérification du projet : python3 blackops.py verifier"""
import sys
from pathlib import Path

from entrainement.datasets_blocs import revalider as revalider_canaux
from entrainement.datasets_serena import revalider
from entrainement.evaluer import evaluer


def verifier() -> int:
    r = evaluer(Path(__file__).resolve().parent / "competences" / "creer_pdf" / "eval")
    print(f"creer_pdf : {r['normaux']} normaux, {r['pieges']} pièges, score {r['score']:.0%}")
    total, erreurs = revalider()
    print(f"contrats Serena : {total} exemples, {erreurs} erreurs")
    n, e = revalider_canaux()
    print(f"canaux Serena : {n} réponses, {e} erreurs")
    return 0 if r["score"] == 1.0 and total and n and not erreurs and not e else 1


if __name__ == "__main__":
    if sys.argv[1:] != ["verifier"]:
        sys.exit("usage : python3 blackops.py verifier")
    sys.exit(verifier())
