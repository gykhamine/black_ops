"""Audit système (section 7)."""
from __future__ import annotations

from introspection.etat import etat_systeme


def auditer() -> dict:
    """ss -tuln, rpm -Va, permissions, services exposés, erreurs du journal."""
    return etat_systeme()
