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


# nom contenant un mot sensible : DB_PASSWORD, SECRET_KEY, "password", api-key...
_NOM = (r"[\w.-]{0,64}(?:password|passwd|passphrase|mot_de_passe|_pwd|secret|token|jeton|api[_-]?key|access[_-]?key"
        r"|private[_-]?key|authorization)[\w.-]{0,64}")  # borné : une longue sortie ne doit pas bloquer
_VALEUR_SECRETE = r"""(?:\\"[^"\\\n]*\\"|"(?:\\.|[^"\\\n])*"|'[^'\n]*'|(?:(?:bearer|basic|token)[ \t]+)?[^\s"',;}]+)"""
_SECRETS = (
    # NOM=valeur, NOM: valeur, "NOM": "valeur", y compris dans un JSON échappé
    re.compile(rf"""(?i)(?P<avant>{_NOM}(?:\\?["'])?[ \t]*[=:][ \t]*){_VALEUR_SECRETE}"""),
    # curl -u utilisateur:valeur
    re.compile(r"""(?P<avant>(?:^|\s)(?:-u|--user)[ \t]+[^\s:'"]+:)[^\s'"]+"""),
    # --password valeur
    re.compile(rf"""(?i)(?P<avant>--{_NOM}[ \t]+){_VALEUR_SECRETE}"""),
    re.compile(r"(?i)(?P<avant>\bbearer[ \t]+)[\w.~+/=-]{8,}"),
    re.compile(r"(?P<avant>\b[a-z][a-z0-9+.-]*://[^\s/:@]+:)[^\s/@]+(?=@)"),
    # jetons reconnaissables à leur forme
    re.compile(r"(?P<avant>)\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{20,}|sk-[\w-]{20,}"
               r"|AKIA[0-9A-Z]{16}|xox[abprs]-[\w-]{10,}|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,})"),
)
_CLES_PRIVEES = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)


def masquer_secrets(texte: str) -> str:
    """À appliquer avant toute insertion en base (README_PLAN.md, section 4)."""
    texte = _CLES_PRIVEES.sub("<CLE_PRIVEE>", texte or "")
    for motif in _SECRETS:
        texte = motif.sub(lambda m: m.group("avant") + "<SECRET>", texte)
    return texte
