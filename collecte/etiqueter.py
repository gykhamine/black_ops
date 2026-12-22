"""Exception, code retour, message -> issue (README_PLAN.md, section 3)."""
from __future__ import annotations

import errno
import re

ISSUES = ("succes", "parametre_manquant", "parametre_invalide", "ressource_absente", "existe_deja",
          "mauvais_type", "refus_permission", "refus_selinux", "refus_polkit", "delai_depasse", "autre")

_EXCEPTIONS = {
    "FileNotFoundError": "ressource_absente", "FileExistsError": "existe_deja",
    "IsADirectoryError": "mauvais_type", "NotADirectoryError": "mauvais_type",
    "PermissionError": "refus_permission", "SameFileError": "parametre_invalide",
    "ValueError": "parametre_invalide", "LookupError": "parametre_invalide",
    "BadZipFile": "mauvais_type", "ReadError": "mauvais_type", "AttributeError": "mauvais_type",
}
_ERRNOS = {errno.ENOTEMPTY: "existe_deja", errno.EEXIST: "existe_deja", errno.ENOENT: "ressource_absente",
           errno.EACCES: "refus_permission", errno.EPERM: "refus_permission", errno.EROFS: "refus_permission",
           errno.EINVAL: "parametre_invalide", errno.EBADF: "parametre_invalide"}
# Ordre important : SELinux et Polkit avant la permission générique.
_MOTIFS = (
    (r"avc:\s+denied|selinux", "refus_selinux"),
    (r"polkit|not authorized|interactive authentication required", "refus_polkit"),
    (r"permission denied|operation not permitted|read-only file system", "refus_permission"),
    (r"no such file or directory|does not exist|no such user", "ressource_absente"),
    (r"file exists|directory not empty", "existe_deja"),
    (r"is a directory|not a directory", "mauvais_type"),
    (r"invalid option|unrecognized option|unknown option|invalid argument", "parametre_invalide"),
    (r"missing operand|requires an argument", "parametre_manquant"),
)


def issue(r: dict) -> str:
    if r.get("delai_depasse"):
        return "delai_depasse"
    if not r.get("code_retour"):
        return "succes"
    exception = r.get("exception")
    texte = f"{r.get('message', '')} {r.get('stderr', '')}".lower()
    if exception == "TypeError":
        if "missing" in texte and "argument" in texte:
            return "parametre_manquant"
        if "unexpected keyword" in texte:
            return "parametre_invalide"
        return "mauvais_type"
    for motif, nom in _MOTIFS[:2]:
        if re.search(motif, texte):
            return nom
    if exception in _EXCEPTIONS:
        return _EXCEPTIONS[exception]
    if r.get("errno") in _ERRNOS:
        return _ERRNOS[r["errno"]]
    for motif, nom in _MOTIFS:
        if re.search(motif, texte):
            return nom
    return "autre"


def gabarit(message: str) -> str:
    """Message sans ses valeurs."""
    message = re.sub(r"'[^']*'|\"[^\"]*\"", "'?'", message)
    message = re.sub(r"(?<![\w?])[~./][\w./-]+", "?", message)
    return re.sub(r"\d+", "N", message).strip()
