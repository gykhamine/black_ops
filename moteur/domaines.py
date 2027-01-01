"""Discipline d'une capacité, d'après son module (catalogue/domaines.json). Inconnu : « non_classe »."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
NON_CLASSE = "non_classe"


@lru_cache(maxsize=1)
def _table() -> dict[str, str]:
    brut = json.loads((RACINE / "catalogue" / "domaines.json").read_text(encoding="utf-8"))
    return {module: discipline for discipline, modules in brut.items() for module in modules}


def discipline(module: str) -> str:
    """Le préfixe le plus long décide ; sinon le nom de fichier (capacités de Serena et d'agentgy)."""
    parties = module.split(".")
    for i in range(len(parties), 0, -1):
        if trouve := _table().get(".".join(parties[:i])):
            return trouve
    return next((_table()[p] for p in reversed(parties) if p in _table()), NON_CLASSE)


def de_action(action_id: str) -> str:
    genre, _, reste = action_id.partition(":")
    if genre == "cmd":
        return "systeme"
    return discipline(reste)


def classer_catalogue() -> dict[str, int]:
    """Classe chaque capacité (une fonction ou une méthode = une étape). Écrit donnees/disciplines.jsonl."""
    from collecte import base, catalogue_geant as cat

    lignes = []
    for fichier in sorted((RACINE / "catalogue").glob("*_capacites.jsonl")):
        for brut in fichier.read_text(encoding="utf-8").splitlines():
            if brut.strip():
                x = json.loads(brut)
                module = Path(x["source"]).with_suffix("").as_posix().replace("/", ".")
                lignes.append({"id": x["id"], "discipline": discipline(module)})
    for dossier in sorted((cat.racine() / "modules").glob("*")):
        nom = cat._lire_json(dossier / "module.json").get("nom")
        if nom:
            lignes += [{"id": f["id"], "discipline": discipline(nom)}
                       for f in cat._lire_lignes(dossier / "fonctions.jsonl")]
    (base.dossier_donnees() / "disciplines.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes), encoding="utf-8")
    comptes = {}
    for x in lignes:
        comptes[x["discipline"]] = comptes.get(x["discipline"], 0) + 1
    return comptes
