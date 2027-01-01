"""Vocabulaire commun à tous les micro-modèles (cahier, 25.5 et 29.1) : BPE de 4 096 jetons.

Un seul fichier, socle/vocabulaire.json, construit par `python3 -m entrainement.socle_commun`.
Tous les experts générateurs lisent les mêmes jetons ; chaque .gy note l'empreinte utilisée.
"""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

FICHIER = Path(__file__).resolve().parents[1] / "socle" / "vocabulaire.json"
TAILLE = 4096
SPECIAUX = ("<pad>", "<unk>", "<debut>", "<fin>", "<sep>")
PAD, INCONNU, DEBUT, FIN, SEP = range(len(SPECIAUX))


class VocabulaireAbsent(RuntimeError):
    pass


@lru_cache(maxsize=4)
def _charger(chemin: str):
    from tokenizers import Tokenizer
    if not Path(chemin).is_file():
        raise VocabulaireAbsent(f"{chemin} absent : lancer python3 -m entrainement.socle_commun")
    return Tokenizer.from_file(chemin)


def encoder(texte: str, chemin: Path = FICHIER) -> list[int]:
    return _charger(str(chemin)).encode(texte).ids


def decoder(jetons: list[int], chemin: Path = FICHIER) -> str:
    return _charger(str(chemin)).decode(jetons)


def empreinte(chemin: Path = FICHIER) -> str:
    return hashlib.sha256(Path(chemin).read_bytes()).hexdigest()
