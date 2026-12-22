"""Exécute un cas de creer_pdf dans un dossier temporaire (section 19.2)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from competences.creer_pdf.verificateur import verifier
from moteur.chaine import Refus, traiter

SABOTAGES = ("page_manquante", "titre_absent")


def _saboter(sortie: Path, sabotage: str, nb_pages: int) -> None:
    """Remplace le PDF produit par un PDF FAUX mais valide (aucune erreur à l'écriture)."""
    if sabotage == "page_manquante":
        lecteur, ecrivain = PdfReader(str(sortie)), PdfWriter()
        for page in lecteur.pages[:-1]:
            ecrivain.add_page(page)
        with sortie.open("wb") as f:
            ecrivain.write(f)
    else:  # titre_absent : même nombre de pages, aucun texte
        page = canvas.Canvas(str(sortie), pagesize=A4)
        for _ in range(nb_pages):
            page.showPage()
        page.save()


def executer_cas(cas: dict) -> bool:
    """cas = {titre, images: [{nom, valide}], attendu: 'pdf' | 'erreur', sabotage?: str}.

    attendu 'pdf'    : le code s'exécute ET le résultat passe verifier() (19.2).
    attendu 'erreur' : le code échoue proprement et ne laisse aucun fichier.
    sabotage         : le PDF produit est falsifié ; le cas réussit seulement si
                       verifier() le rejette (« un PDF faux mais produit sans erreur est rejeté »).
    """
    with tempfile.TemporaryDirectory() as dossier:
        d = Path(dossier)
        chemins = []
        for image in cas["images"]:
            chemin = d / image["nom"]
            if image["valide"] is True:
                Image.new("RGB", (64, 48), "white").save(chemin)
            elif image["valide"] is False:
                chemin.write_text("ceci n'est pas une image")
            chemins.append(str(chemin))  # valide = None : fichier absent
        sortie = d / "sortie.pdf"
        demande = f"creer_pdf({cas['titre']!r}, {chemins!r}, {str(sortie)!r})"
        try:
            code = traiter(demande)
            r = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=60)
        except (Refus, subprocess.TimeoutExpired):
            return False
        if cas["attendu"] == "erreur":
            return r.returncode != 0 and not sortie.exists()
        if r.returncode != 0 or not sortie.exists() or not sortie.read_bytes().startswith(b"%PDF"):
            return False
        demande_verif = {"titre": cas["titre"], "images": chemins}
        if cas.get("sabotage"):
            _saboter(sortie, cas["sabotage"], len(chemins))
            return bool(verifier(demande_verif, sortie))
        return not verifier(demande_verif, sortie)
