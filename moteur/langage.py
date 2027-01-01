"""Représentation d'une demande dans n'importe quelle écriture (latine, arabe, chinoise...)."""
from __future__ import annotations

import unicodedata
import zlib

import numpy as np

TAILLE = 2048


def normaliser(texte: str) -> str:
    """Casse et accents latins retirés ; les marques des autres écritures sont gardées."""
    texte = unicodedata.normalize("NFD", texte.casefold())
    texte = "".join(c for c in texte if not "\u0300" <= c <= "\u036f")
    texte = unicodedata.normalize("NFKC", texte)
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in texte).split())


def vecteur(texte: str) -> np.ndarray:
    """N-grammes de 2 à 5 caractères : le chinois n'a pas d'espaces entre les mots."""
    texte = f" {normaliser(texte)} "
    v = np.zeros(TAILLE)
    for n in (2, 3, 4, 5):
        for i in range(len(texte) - n + 1):
            v[zlib.crc32(texte[i:i + n].encode()) % TAILLE] += 1
    norme = np.linalg.norm(v)
    return v / norme if norme else v
