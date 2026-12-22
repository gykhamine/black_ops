"""Datasets Serena : python3 -m entrainement.datasets_serena [dossier_source_serena]

Chaque étiquette est recalculée par le vérificateur ou par Signature.bind.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from introspection.serena.capacites import RACINE, extraire
from introspection.serena.contrats import verifier_extension

DOSSIER = RACINE / "socle" / "serena"


def est_eval(source: str) -> bool:
    return int(hashlib.sha256(source.encode()).hexdigest(), 16) % 10 in (0, 1)


def ligne(famille, source, origine, **champs):
    ex = hashlib.sha256(json.dumps([famille, source, champs], sort_keys=True).encode()).hexdigest()[:12]
    return {"ex": ex, "famille": famille, "source": source, "origine": origine, "verifie": True, **champs}


def capacites(dossier: Path):
    lignes, fiches = [], []
    entrees, illisibles = extraire(dossier)
    for fiche, sig in entrees:
        fiches.append(fiche)
        source = fiche["id"]
        lignes.append(ligne("serena_capacites", source, "introspection", tache="fiche", entree=source,
                            sortie={k: fiche[k] for k in ("type", "source", "params", "resume")}))
        if fiche["resume"]:
            lignes.append(ligne("serena_capacites", source, "introspection", tache="trouver",
                                entree=fiche["resume"], sortie={"id": source}))
        if sig is None:
            continue
        positionnels = [p for p in sig.parameters.values()
                        if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        obligatoires_nommes = {p.name: None for p in sig.parameters.values()
                               if p.default is p.empty and p.kind is p.KEYWORD_ONLY}
        essais = [(len(positionnels), obligatoires_nommes),
                  (max(len(positionnels) - 1, 0), obligatoires_nommes),
                  (len(positionnels), {**obligatoires_nommes, "parametre_inconnu": None})]
        for n, nommes in essais:
            try:
                sig.bind(*[None] * n, **nommes)
                verdict = {"valide": True}
            except TypeError as e:
                verdict = {"valide": False, "motif": str(e)}
            lignes.append(ligne("serena_capacites", source, "execution", tache="valider_appel",
                                entree={"id": source, "positionnels": n, "nommes": sorted(nommes)},
                                sortie=verdict))
    return lignes, fiches, illisibles


def extensions():
    lignes = []
    for nom in ("horloge", "meteo", "batterie", "notes", "reseau", "disque", "minuteur", "volume",
                "capture", "presse_papiers"):
        meta = {"uuid": f"{nom}@gscode.local", "name": nom, "description": f"Extension {nom}",
                "shell-version": ["50"]}
        js = ("import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';\n\n"
              f"export default class {nom.title().replace('_', '')} extends Extension {{\n"
              "    enable() {\n        this._actif = true;\n    }\n\n"
              "    disable() {\n        this._actif = null;\n    }\n}\n")
        bon = {"metadata.json": json.dumps(meta), "extension.js": js}
        variantes = [bon]
        for champ in meta:
            variantes.append({**bon, "metadata.json": json.dumps({k: v for k, v in meta.items() if k != champ})})
        variantes += [
            {**bon, "metadata.json": json.dumps({**meta, "uuid": nom})},
            {**bon, "metadata.json": json.dumps({**meta, "shell-version": "50"})},
            {**bon, "metadata.json": "{"},
            {**bon, "extension.js": js.replace("disable()", "arreter()")},
            {**bon, "extension.js": js.replace("enable() {", "demarrer() {", 1)},
            {**bon, "extension.js": js.replace("export default ", "")},
            {**bon, "extension.js": "const St = imports.gi.St;\n" + js},
            {"extension.js": js},
            {"metadata.json": bon["metadata.json"]},
        ]
        for v in variantes:
            motifs = verifier_extension(v)
            assert bool(motifs) == (v != bon), (v, motifs)
            lignes.append(ligne("serena_extensions", f"extension:{nom}", "execution", tache="verifier",
                                entree=v, sortie={"motifs": motifs}))
    return lignes


def ecrire(chemin: Path, lignes):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    uniques = {l["ex"]: l for l in lignes}.values()
    chemin.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in uniques), encoding="utf-8")
    print(f"{chemin.relative_to(RACINE)} : {len(uniques)}")


def construire(dossier: Path):
    lignes_cap, fiches, illisibles = capacites(dossier)
    (RACINE / "catalogue" / "serena_capacites.jsonl").write_text(
        "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in fiches), encoding="utf-8")
    print(f"catalogue/serena_capacites.jsonl : {len(fiches)} fiches, {len(illisibles)} fichiers illisibles {illisibles}")
    for nom, lignes in (("capacites", lignes_cap), ("contrats_extensions", extensions())):
        ecrire(DOSSIER / f"{nom}.jsonl", [l for l in lignes if not est_eval(l["source"])])
        ecrire(DOSSIER / "eval" / f"{nom}.jsonl", [l for l in lignes if est_eval(l["source"])])


def revalider() -> tuple[int, int]:
    """Recalcule les étiquettes des contrats enregistrés : (total, erreurs)."""
    total = erreurs = 0
    for f in DOSSIER.rglob("contrats_*.jsonl"):
        for l in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
            motifs = verifier_extension(l["entree"])
            total += 1
            erreurs += motifs != l["sortie"]["motifs"]
    return total, erreurs


if __name__ == "__main__":
    construire(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else RACINE / "blackops-lib")
