"""Vérification du RÉSULTAT de creer_pdf (section 19.2, étape 14 de la section 8).

Un code qui s'exécute sans erreur n'est pas forcément juste. Ce module relit
le PDF produit et contrôle trois choses, indépendamment du gabarit :
  1. le fichier existe et est un PDF lisible ;
  2. il a exactement une page par image lisible ;
  3. chaque page contient le titre.

Il rend la liste des motifs d'échec (vide = résultat vérifié), jamais de prose.
"""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PyPdfError


def _normaliser(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def images_lisibles(chemins: list[str]) -> int:
    """Nombre d'images que PIL sait ouvrir et vérifier (même critère que le gabarit, recalculé)."""
    n = 0
    for chemin in chemins:
        try:
            with Image.open(chemin) as img:
                img.verify()
        except (OSError, SyntaxError, ValueError):
            continue
        n += 1
    return n


def verifier(demande: dict, resultat: Path | str) -> list[str]:
    """demande = {titre, images: [chemins], ...} ; resultat = chemin du PDF produit.

    Retourne les motifs d'échec : fichier_absent, pdf_illisible, aucune_page,
    pages_incorrectes, titre_absent.
    """
    resultat = Path(resultat)
    if not resultat.is_file():
        return ["fichier_absent"]
    try:
        lecteur = PdfReader(str(resultat))
        pages = list(lecteur.pages)
    except (PyPdfError, OSError, ValueError, KeyError):
        return ["pdf_illisible"]
    if not pages:
        return ["aucune_page"]

    erreurs = []
    attendues = images_lisibles(list(demande["images"]))
    if len(pages) != attendues:
        erreurs.append("pages_incorrectes")

    titre = _normaliser(demande["titre"])
    try:
        textes = [_normaliser(p.extract_text() or "") for p in pages]
    except (PyPdfError, ValueError, KeyError):
        return erreurs + ["pdf_illisible"]
    if not all(titre in t for t in textes):
        erreurs.append("titre_absent")
    return erreurs
