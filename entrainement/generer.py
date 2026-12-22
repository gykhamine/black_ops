"""Génération d'exemples (section 13, 19.1)."""
from __future__ import annotations


def generer_exemples(competence: str) -> list[dict]:
    """La réponse est calculée par exécution, jamais écrite à la main."""
    if competence != "creer_pdf":
        return []
    from .cas import executer_cas
    ok, ko = {"nom": "a.png", "valide": True}, {"nom": "b.png", "valide": False}
    candidats = [
        {"titre": titre, "images": images, "attendu": "pdf" if ok in images else "erreur"}
        for titre in ("Rapport", "Chantier n° 2", "L'été")
        for images in ([ok], [ok, ko], [ko], [])
    ]
    return [dict(c, ok=True) for c in candidats if executer_cas(c)]
