"""Installation / export d'une compétence (section 11.6)."""
from __future__ import annotations

from pathlib import Path
from .format_gy import lire_gy


def valider_paquet(chemin_gy: Path, env_hash_courant: str) -> dict:
    """Valide un .gy avant installation. Lève ValueError si invalide."""
    entete, poids = lire_gy(chemin_gy)
    if entete.get("env_hash") != env_hash_courant:
        raise ValueError("env_hash différent du catalogue courant")
    return entete
