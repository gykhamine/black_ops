"""Vérification du projet : python3 blackops.py verifier"""
import sys
from pathlib import Path

from entrainement.datasets_binaires import verifier as verifier_binaires
from entrainement.datasets_blocs import revalider as revalider_canaux
from entrainement.datasets_erreurs import verifier as verifier_erreurs
from entrainement.datasets_esp32 import verifier as verifier_esp32
from entrainement.datasets_serena import revalider
from entrainement.evaluer import evaluer


def verifier() -> int:
    r = evaluer(Path(__file__).resolve().parent / "competences" / "creer_pdf" / "eval")
    print(f"creer_pdf : {r['normaux']} normaux, {r['pieges']} pièges, score {r['score']:.0%}")
    total, erreurs = revalider()
    print(f"contrats Serena : {total} exemples, {erreurs} erreurs")
    n, e = revalider_canaux()
    print(f"canaux Serena : {n} réponses, {e} erreurs")
    nb, ko = verifier_erreurs()
    print(f"suivi des erreurs : {nb} exemples, {ko} erreurs")
    np_, kp = verifier_esp32()
    print(f"ESP32 : {np_} exemples, {kp} erreurs")
    nbi, kb = verifier_binaires()
    print(f"binaires : {nbi} exemples, {kb} erreurs")
    return 0 if nbi and not kb and np_ and not kp and r["score"] == 1.0 and total and n and nb and not erreurs and not e and not ko else 1


if __name__ == "__main__":
    if sys.argv[1:] != ["verifier"]:
        sys.exit("usage : python3 blackops.py verifier")
    sys.exit(verifier())
