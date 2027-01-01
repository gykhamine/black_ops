"""Image ou caméra -> texte lu, codes QR, et classement si un modèle ONNX est fourni."""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import Indisponible

OCTETS_MAX = 20 * 1024 * 1024
_LANGUES = re.compile(r"[a-z_]{3,12}(\+[a-z_]{3,12})*")


def decoder(octets: bytes):
    if not octets or len(octets) > OCTETS_MAX:
        raise Indisponible("taille_image_invalide")
    import cv2
    import numpy as np
    image = cv2.imdecode(np.frombuffer(octets, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise Indisponible("image_illisible")
    return image


def capturer(camera: int = 0) -> bytes:
    """Une photo de la caméra de cette machine, en JPEG."""
    import cv2
    flux = cv2.VideoCapture(camera)
    try:
        if not flux.isOpened():
            raise Indisponible("camera_indisponible")
        for _ in range(10):  # laisser l'exposition se régler
            ok, image = flux.read()
        if not ok:
            raise Indisponible("camera_indisponible")
    finally:
        flux.release()
    return cv2.imencode(".jpg", image)[1].tobytes()


def lire_texte(image, langues: str = "fra+eng") -> str:
    if not _LANGUES.fullmatch(langues):
        raise Indisponible("langue_invalide")
    import cv2
    import pytesseract
    try:
        return pytesseract.image_to_string(cv2.cvtColor(image, cv2.COLOR_BGR2RGB), lang=langues, timeout=60).strip()
    except (pytesseract.TesseractError, pytesseract.TesseractNotFoundError, RuntimeError) as e:
        raise Indisponible("ocr_indisponible") from e


def lire_qr(image) -> str:
    import cv2
    return cv2.QRCodeDetector().detectAndDecode(image)[0]


def classer(image, combien: int = 5) -> list[dict] | None:
    """None si aucun modèle n'est configuré. Prétraitement 224x224, valeurs entre -1 et 1."""
    modele = os.environ.get("BLACKOPS_VISION_MODELE")
    if not modele:
        return None
    import cv2
    import numpy as np
    try:
        reseau = cv2.dnn.readNet(modele)
        reseau.setInput(cv2.dnn.blobFromImage(image, 1 / 127.5, (224, 224), (127.5,) * 3, swapRB=True, crop=True))
        scores = np.asarray(reseau.forward()).ravel()
        fichier = os.environ.get("BLACKOPS_VISION_LABELS")
        noms = Path(fichier).read_text(encoding="utf-8").splitlines() if fichier else []
    except (cv2.error, OSError) as e:
        raise Indisponible("modele_vision_invalide") from e
    return [{"nom": noms[i] if i < len(noms) else str(i), "score": float(scores[i])}
            for i in np.argsort(scores)[::-1][:combien]]


def analyser(octets: bytes, langues: str = "fra+eng") -> dict:
    image = decoder(octets)
    return {"texte": lire_texte(image, langues), "qr": lire_qr(image), "objets": classer(image)}
