"""Export .gy depuis un point de reprise (section 15.2).

Règle : pickle.load autorisé UNIQUEMENT ici, dans le worker, sur un point de
reprise écrit par le worker lui-même (empreinte vérifiée avant lecture).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

EXCEPTIONS = {"entrainement/exporter_gy.py": {"pickle.load"}}


def exporter(point_reprise: Path, sortie_gy: Path, entete: dict) -> str:
    """TODO (section 15.2, étape 24) : lit le point de reprise (pickle permis ici),
    écrit le .gy via modeles.format_gy.ecrire_gy, ajoute le hachage de bloc (22.4)."""
    raise NotImplementedError
