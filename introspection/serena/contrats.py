"""Contrat public des extensions GNOME (ESM, GNOME 45 et suivants), contrôle statique."""
from __future__ import annotations

import json
import re


def verifier_extension(fichiers: dict[str, str]) -> list[str]:
    """fichiers : {'metadata.json': ..., 'extension.js': ...}"""
    motifs = []
    try:
        meta = json.loads(fichiers["metadata.json"])
        if not isinstance(meta, dict):
            raise ValueError
    except KeyError:
        meta, motifs = None, ["metadata_absent"]
    except ValueError:
        meta, motifs = None, ["metadata_illisible"]
    if meta is not None:
        motifs += [f"champ_absent:{c}" for c in ("uuid", "name", "description", "shell-version")
                   if not meta.get(c)]
        if meta.get("uuid") and not re.fullmatch(r"[A-Za-z0-9._-]+@[A-Za-z0-9._-]+", str(meta["uuid"])):
            motifs.append("uuid_invalide")
        if meta.get("shell-version") and not isinstance(meta["shell-version"], list):
            motifs.append("shell_version_pas_une_liste")
    js = fichiers.get("extension.js")
    if js is None:
        return motifs + ["extension_js_absent"]
    if not re.search(r"export\s+default\s+class\s+\w*\s*extends\s+Extension\b", js):
        motifs.append("classe_par_defaut_absente")
    for methode in ("enable", "disable"):
        if not re.search(rf"^\s*{methode}\s*\(\s*\)\s*\{{", js, re.M):
            motifs.append(f"methode_absente:{methode}")
    if re.search(r"\bimports\.(gi|ui|misc)\b", js):
        motifs.append("import_ancien_format")
    return motifs
