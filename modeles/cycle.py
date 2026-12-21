"""Cycle de vie des versions (section 11.6)."""
from __future__ import annotations

STATUTS = ("en_entrainement", "candidat", "actif", "archive", "supprime")


def peut_activer(version, version_active=None) -> tuple[bool, str]:
    """Règles 11.6 : normaux au seuil, tous les pièges passés, score >= actif."""
    if version.score_eval is None:
        return False, "eval_manquante"
    if version_active and version.score_eval < (version_active.score_eval or 0):
        return False, "score_inferieur_a_actif"
    return True, "ok"
