"""Appels d'outils au format OpenAI (section 10.1 `agent_autonome`, joint J8)."""
from __future__ import annotations

import json
import shlex


def appel_bash(code: str, identifiant: str = "t1") -> dict:
    """Enveloppe du code Python vérifié dans un appel d'outil `bash`.

    `arguments` est une chaîne JSON, comme l'exige le client (`json.loads(arguments)`).
    """
    commande = f"python3 -c {shlex.quote(code)}"
    return {
        "id": identifiant,
        "type": "function",
        "function": {"name": "bash", "arguments": json.dumps({"command": commande}, ensure_ascii=False)},
    }
