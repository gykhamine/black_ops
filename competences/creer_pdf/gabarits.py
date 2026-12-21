"""Gabarit creer_pdf (section 5, 26.1)."""
from __future__ import annotations


def gabarit_creer_pdf(plan: dict) -> str:
    """Développe le plan en code Python conforme à la section 26.1."""
    args = plan.get("args", {})
    return f"""import os, tempfile
from pathlib import Path
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

def creer_pdf(titre, images, sortie):
    sortie = Path(sortie)
    valides = []
    for chemin in map(Path, images):
        try:
            with Image.open(chemin) as img:
                taille = img.size
                img.verify()
        except (OSError, SyntaxError, ValueError):
            continue
        valides.append((chemin, taille))
    if not valides:
        raise ValueError("aucune image lisible")
    fd, temporaire = tempfile.mkstemp(dir=sortie.parent, suffix=".partiel")
    os.close(fd)
    try:
        largeur, hauteur = A4
        page = canvas.Canvas(temporaire, pagesize=A4)
        for chemin, (l, h) in valides:
            echelle = min((largeur - 80) / l, (hauteur - 140) / h)
            page.setFont("Helvetica-Bold", 16)
            page.drawString(40, hauteur - 50, titre)
            page.drawImage(str(chemin), 40, hauteur - 80 - h * echelle, l * echelle, h * echelle)
            page.showPage()
        page.save()
        os.replace(temporaire, sortie)
    finally:
        Path(temporaire).unlink(missing_ok=True)
    return str(sortie)
"""
