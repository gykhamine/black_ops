"""Masquage des valeurs nommées (section 18, joint J9).

Stratégie : extracteurs fixes (chemins, nombres, URL, guillemets), puis le
modèle DÉSIGNE le segment restant (début, fin) — il ne le recopie jamais.
"""
from __future__ import annotations

import re

_EXTRACTEURS = [
    ("FICHIER", re.compile(r"[\w./\\-]+\.(?:png|jpg|jpeg|pdf|txt|csv|xlsx|docx)")),
    ("URL", re.compile(r"https?://[^\s]+")),
    ("NOMBRE", re.compile(r"\b\d+(?:\.\d+)?\b")),
    ("CHEMIN", re.compile(r"(?:~|/)[\w./-]+")),
]


def masquer(demande: str) -> tuple[str, dict[str, str]]:
    """Remplace les valeurs par FICHIER_1, NOMBRE_1, etc. Retourne (texte, table)."""
    table: dict[str, str] = {}
    compteurs: dict[str, int] = {}

    def remplacer(genre: str, valeur: str) -> str:
        compteurs[genre] = compteurs.get(genre, 0) + 1
        cle = f"{genre}_{compteurs[genre]}"
        table[cle] = valeur
        return cle

    texte = demande
    for genre, motif in _EXTRACTEURS:
        def _sub(m, g=genre):
            return remplacer(g, m.group(0))
        texte = motif.sub(_sub, texte)
    # Reste : segments entre guillemets ou apostrophes
    texte = re.sub(r"'([^']{2,})'", lambda m: remplacer("TEXTE", m.group(1)), texte)
    texte = re.sub(r'"([^"]{2,})"', lambda m: remplacer("TEXTE", m.group(1)), texte)
    return texte, table


def demasquer(texte: str, table: dict[str, str]) -> str:
    """Remet les vraies valeurs comme littéraux Python échappés (repr)."""
    if not table:
        return texte
    cles = "|".join(map(re.escape, sorted(table, key=len, reverse=True)))
    return re.sub(cles, lambda m: repr(table[m.group(0)]), texte)
