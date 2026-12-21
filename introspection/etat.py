"""Santé du système (section 6, joint J5).

Correctif J5 : ne jamais couper un JSON ; signaler tronque.
"""
from __future__ import annotations

import json
import shutil
import subprocess


def cmd(*args, delai: int = 30, limite: int = 2_000_000) -> dict:
    """Commande en lecture seule, sans shell. Sortie trop longue signalée, pas coupée."""
    if shutil.which(args[0]) is None:
        return {"ok": False, "erreur": "absent", "sortie": "", "tronque": False}
    try:
        r = subprocess.run(
            args, capture_output=True, text=True, errors="replace", timeout=delai
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"ok": False, "erreur": type(e).__name__, "sortie": "", "tronque": False}
    tronque = len(r.stdout) > limite
    return {
        "ok": r.returncode == 0 and not tronque,
        "erreur": r.stderr[-500:],
        "sortie": "" if tronque else r.stdout,
        "tronque": tronque,
    }


SONDES = {
    "arborescence": ("findmnt", "-J"),
    "disques": ("df", "-P"),
    "memoire": ("free", "-b"),
    "charge": ("cat", "/proc/loadavg"),
    "processus": ("ps", "-eo", "pid,user,comm,%cpu,%mem", "--sort=-%cpu"),
    "services": ("systemctl", "list-units", "--type=service", "--all", "--no-pager"),
    "services_en_echec": ("systemctl", "--failed", "--no-pager"),
    "erreurs_journal": ("journalctl", "-b", "-p", "err", "-n", "200", "--no-pager"),
    "ports": ("ss", "-tuln"),
}


def etat_systeme() -> dict:
    return {nom: cmd(*args) for nom, args in SONDES.items()}


if __name__ == "__main__":
    print(json.dumps(etat_systeme(), ensure_ascii=False, indent=1))
