"""Tout appel rendu doit exister dans le catalogue. Sans catalogue construit, rien n'est vérifié."""
from __future__ import annotations

import ast
import shlex

from collecte import base, catalogue_geant as cat


def _connus(module: str) -> dict[str, dict] | None:
    dossier = cat.racine() / "modules" / cat._nom_dossier(module)
    if cat._lire_json(dossier / "module.json").get("etat") != "ok":
        return None
    fiches = {f["nom"]: f for f in cat._lire_lignes(dossier / "fonctions.jsonl")}
    for c in cat._lire_lignes(dossier / "classes.jsonl"):
        fiches[c["nom"]] = c
        fiches.update({m["nom"]: m for m in c["methodes"]})
    return fiches


def _nom(noeud, importes: dict) -> tuple[str, str] | None:
    """(module, nom) d'un appel comme shutil.copy(...) ou pathlib.Path(x).unlink()."""
    parties = []
    while isinstance(noeud, (ast.Attribute, ast.Call)):
        if isinstance(noeud, ast.Attribute):
            parties.insert(0, noeud.attr)
            noeud = noeud.value
        else:
            noeud = noeud.func
    if not (isinstance(noeud, ast.Name) and noeud.id in importes and parties):
        return None
    chemin = [importes[noeud.id], *parties]
    for i in range(len(chemin) - 1, 0, -1):  # le plus long préfixe importé est le module
        if ".".join(chemin[:i]) in importes.values():
            return ".".join(chemin[:i]), ".".join(chemin[i:])
    return None


def absents(code: str) -> list[str]:
    """Appels et paramètres nommés introuvables dans le catalogue."""
    if not (cat.racine() / "modules").is_dir():
        return []
    arbre = ast.parse(code)
    importes = {}
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            for a in n.names:
                importes[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
                importes[a.name] = a.name
    manquants = []
    for n in ast.walk(arbre):
        if not (isinstance(n, ast.Call) and (cible := _nom(n.func, importes))):
            continue
        module, nom = cible
        connus = _connus(module)
        if connus is None or nom not in connus:
            manquants.append(f"{module}.{nom}")
            continue
        params = connus[nom]["params"]
        if params and not any(p["genre"] == "VAR_KEYWORD" for p in params):
            noms = {p["nom"] for p in params}
            manquants += [f"{module}.{nom}({k.arg}=)" for k in n.keywords if k.arg and k.arg not in noms]
    return manquants


def commande_absente(commande: str) -> str | None:
    """Premier programme inconnu, dans chaque partie d'une commande (; | && ||)."""
    dossier = cat.racine() / "commandes"
    if not dossier.is_dir():
        return None
    lecteur = shlex.shlex(commande, posix=True, punctuation_chars=";|&")
    lecteur.whitespace_split = True
    debut = True
    for mot in lecteur:
        if set(mot) <= set(";|&"):
            debut = True
        elif debut and mot != "sudo":
            if not (dossier / cat._nom_dossier(mot) / "commande.json").exists():
                return mot
            debut = False
    return None
