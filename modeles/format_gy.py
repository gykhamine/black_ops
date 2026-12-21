"""Format .gy (section 15). Lecture/écriture binaire avec empreinte SHA-256."""
from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

import numpy as np

MAGIE = b"GYMODEL1"
MAX_OCTETS = 10 * 1024 * 1024
DTYPES = {
    "float32": np.float32,
    "float16": np.float16,
    "int8": np.int8,
    "int32": np.int32,
}


def ecrire_gy(chemin, entete: dict, tenseurs: dict) -> None:
    """Écrit un .gy atomiquement (fichier temporaire + renommage)."""
    entete = dict(entete, tenseurs=[])
    blocs = []
    debut = 0
    for nom, a in tenseurs.items():
        a = np.ascontiguousarray(a)
        entete["tenseurs"].append({
            "nom": nom,
            "dtype": a.dtype.name,
            "forme": list(a.shape),
            "debut": debut,
        })
        blocs.append(a.tobytes())
        debut += len(blocs[-1])
    tete = json.dumps(entete, ensure_ascii=False, sort_keys=True).encode()
    corps = MAGIE + struct.pack("<Q", len(tete)) + tete + b"".join(blocs)
    if len(corps) + 32 > MAX_OCTETS:
        raise ValueError("modèle au-delà de 10 Mo")
    chemin = Path(chemin)
    partiel = chemin.with_suffix(".partiel")
    partiel.write_bytes(corps + hashlib.sha256(corps).digest())
    partiel.replace(chemin)


def lire_gy(chemin) -> tuple[dict, dict]:
    """Lit un .gy ; vérifie la magie et l'empreinte ; retourne (entete, poids)."""
    donnees = Path(chemin).read_bytes()
    if len(donnees) > MAX_OCTETS or donnees[:8] != MAGIE:
        raise ValueError(".gy invalide")
    corps = donnees[:-32]
    if hashlib.sha256(corps).digest() != donnees[-32:]:
        raise ValueError("empreinte incorrecte")
    (n,) = struct.unpack_from("<Q", corps, 8)
    entete = json.loads(corps[16:16 + n])
    base = 16 + n
    poids = {}
    for t in entete["tenseurs"]:
        taille = int(np.prod(t["forme"]))
        a = np.frombuffer(corps, dtype=DTYPES[t["dtype"]], count=taille, offset=base + t["debut"])
        poids[t["nom"]] = a.reshape(t["forme"])
    return entete, poids
