"""--help, man (section 25.3, famille commandes)."""
from __future__ import annotations

import subprocess


def lire_help(commande: str, delai: int = 10) -> str:
    """Retourne la sortie de `commande --help` (lecture seule)."""
    try:
        r = subprocess.run(
            [commande, "--help"], capture_output=True, text=True,
            errors="replace", timeout=delai,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        return f"erreur: {type(e).__name__}"
    return r.stdout or r.stderr
