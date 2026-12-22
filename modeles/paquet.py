"""Installation / export d'une compétence (section 11.6)."""
from __future__ import annotations

import math
import os
import re
import tempfile
from pathlib import Path

import numpy as np

from .format_gy import MAX_OCTETS, lire_gy

SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def _empreinte_hex(chemin: Path) -> str:
    """L'empreinte est les 32 derniers octets du .gy (déjà vérifiée par lire_gy)."""
    with open(chemin, "rb") as f:
        f.seek(-32, os.SEEK_END)
        return f.read(32).hex()


def valider_paquet(chemin_gy: Path, env_hash_courant: str) -> dict:
    """Valide un .gy avant installation. Lève ValueError si invalide.

    Contrôles (11.6) : taille <= 10 Mo, magie et empreinte, convention connue,
    slug de compétence sûr, tenseurs lisibles et finis, env_hash identique au
    catalogue courant, bloc d'éval bien formé s'il est présent.
    Retourne l'en-tête enrichi de `empreinte` et `taille_octets`.
    """
    chemin_gy = Path(chemin_gy)
    taille = chemin_gy.stat().st_size
    if taille > MAX_OCTETS:
        raise ValueError("modèle au-delà de 10 Mo")
    if taille < 8 + 8 + 32:
        raise ValueError(".gy invalide")
    try:
        entete, poids = lire_gy(chemin_gy)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f".gy illisible : {type(e).__name__}") from None

    if not isinstance(entete, dict):
        raise ValueError("en-tête invalide")
    if not str(entete.get("convention", "")).startswith("gy-"):
        raise ValueError("convention inconnue")
    slug = entete.get("competence")
    if not isinstance(slug, str) or not SLUG.match(slug):
        raise ValueError("slug de compétence invalide")
    if entete.get("env_hash") != env_hash_courant:
        raise ValueError("env_hash différent du catalogue courant")

    for nom, a in poids.items():
        if a.dtype.kind == "f" and not np.isfinite(a).all():
            raise ValueError(f"tenseur non fini : {nom}")

    ev = entete.get("eval") or {}
    if not isinstance(ev, dict):
        raise ValueError("bloc eval invalide")
    if "score" in ev:
        s = ev["score"]
        if isinstance(s, bool) or not isinstance(s, (int, float)) or not math.isfinite(s) or not 0 <= s <= 1:
            raise ValueError("score d'éval invalide (attendu entre 0 et 1)")

    return dict(entete, empreinte=_empreinte_hex(chemin_gy), taille_octets=taille)


def prochain_numero(dossier_competence: Path) -> int:
    versions = dossier_competence / "versions"
    nums = [int(p.name[1:]) for p in versions.glob("v[0-9]*") if p.name[1:].isdigit()] if versions.is_dir() else []
    return max(nums, default=0) + 1


def installer_paquet(octets: bytes, env_hash_courant: str, dossier_competences: Path) -> dict:
    """Valide puis range un .gy dans competences/<slug>/versions/vNNN/modele.gy.

    Rejet entier si invalide : rien n'est écrit dans competences/.
    Ne touche pas au fichier ACTIF : une version installée est `candidat`.
    """
    if len(octets) > MAX_OCTETS:
        raise ValueError("modèle au-delà de 10 Mo")
    with tempfile.TemporaryDirectory() as tmp:
        provisoire = Path(tmp) / "paquet.gy"
        provisoire.write_bytes(octets)
        info = valider_paquet(provisoire, env_hash_courant)
        dossier = Path(dossier_competences) / info["competence"]
        numero = prochain_numero(dossier)
        cible = dossier / "versions" / f"v{numero:03d}" / "modele.gy"
        cible.parent.mkdir(parents=True, exist_ok=True)
        partiel = cible.with_suffix(".partiel")
        partiel.write_bytes(octets)
        partiel.replace(cible)
    return {
        "competence": info["competence"],
        "numero": numero,
        "chemin": str(cible),
        "empreinte": info["empreinte"],
        "taille_octets": info["taille_octets"],
        "env_hash": info["env_hash"],
        "score_eval": (info.get("eval") or {}).get("score"),
        "socle": info.get("socle", ""),
    }
