"""Remplit le socle et le dataset creer_pdf : python3 -m entrainement.remplir_datasets

Chaque réponse est calculée par Python ou par exécution (sections 25.3 et 31).
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import inspect
import json
import keyword
import re
import shutil
import subprocess
import tempfile
import textwrap
import warnings
from pathlib import Path

from moteur.chaine import Refus, traiter
from moteur.masquage import demasquer, masquer
from .cas import executer_cas

RACINE = Path(__file__).resolve().parent.parent
ENV = hashlib.sha256((RACINE / "catalogue" / "actions.jsonl").read_bytes()).hexdigest()[:4]
MODULES = ["shutil", "textwrap", "posixpath", "statistics", "json", "fnmatch", "shlex",
           "tempfile", "difflib", "heapq", "bisect", "glob"]
COMMANDES = ["df", "ls", "cat", "du", "wc", "head", "sort", "uname", "ps", "free"]


def ligne(famille, source, origine, **champs):
    ex = hashlib.sha256(json.dumps([famille, source, champs], sort_keys=True).encode()).hexdigest()[:8]
    return {"ex": ex, "famille": famille, "source": source, "origine": origine,
            "env": ENV, "verifie": True, **champs}


def ecrire(chemin, lignes):
    chemin = RACINE / chemin
    uniques = {l["ex"]: l for l in lignes}.values()
    chemin.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in uniques), encoding="utf-8")
    print(f"{chemin.relative_to(RACINE)} : {len(uniques)}")


def pour_eval(source):  # 31.1 : séparation par fonction source
    return int(hashlib.sha256(source.encode()).hexdigest(), 16) % 10 in (0, 1)


def fonctions():
    for nom_module in MODULES:
        module = importlib.import_module(nom_module)
        for nom, f in sorted(vars(module).items()):
            if not nom.startswith("_") and inspect.isfunction(f):
                yield f"py:{nom_module}.{nom}", f


def erreur_syntaxe(code):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ast.parse(code)
    except SyntaxError as e:
        return {"ligne": e.lineno, "colonne": e.offset, "nature": e.msg}
    return None


def socle_python():
    syntaxe, signatures, structures, indices = [], [], [], []
    for mot in keyword.kwlist + keyword.softkwlist:
        syntaxe.append(ligne("syntaxe", f"mot:{mot}", "introspection", tache="mot_cle", mot=mot,
                             sortie={"souple": mot in keyword.softkwlist}))
    for source, f in fonctions():
        sig = inspect.signature(f)
        params = list(sig.parameters.values())
        fiche = {"nom": f.__name__, "params": [{"nom": p.name, "genre": p.kind.name} for p in params]}
        signatures.append(ligne("signatures", source, "introspection", tache="fiche", sortie=fiche))
        requis = [p for p in params if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        for n in {len(requis), max(len(requis) - 1, 0)}:
            appel = f"{f.__name__}({', '.join(['None'] * n)})"
            try:
                sig.bind(*[None] * n)
                sortie = {"valide": True}
            except TypeError as e:
                sortie = {"valide": False, "motif": str(e)}
            signatures.append(ligne("signatures", source, "execution", tache="valider",
                                    fiche=f"{f.__name__}{sig}", appel=appel, sortie=sortie))
        try:
            code = textwrap.dedent(inspect.getsource(f))
        except (OSError, TypeError):  # fonction sans source récupérable (générée, C, etc.)
            continue
        if len(code) > 1200 or erreur_syntaxe(code):
            continue
        noeud = ast.parse(code).body[0]
        structures.append(ligne("structures", source, "introspection", tache="squelette", code=code,
                                sortie={"fonction": noeud.name, "arguments": [a.arg for a in noeud.args.args],
                                        "docstring": ast.get_docstring(noeud)}))
        casses = [code.replace("):\n", ")\n", 1), code.replace("(", "", 1),
                  code.replace("def ", "def class ", 1)]
        for casse in casses:
            erreur = erreur_syntaxe(casse)
            if casse != code and erreur:
                syntaxe.append(ligne("syntaxe", source, "execution", tache="localiser", code=casse, sortie=erreur))
                syntaxe.append(ligne("syntaxe", source, "execution", tache="corriger", code=casse, sortie=code))
        noms = [p.name for p in params]
        for annonces, coherent in ((noms, True), (noms + ["inexistant"], False)):
            indices.append(ligne("indices", source, "introspection", signature=f"{f.__name__}{sig}",
                                 indices={"recoit": annonces}, sortie={"coherent": coherent}))
    return {"python_syntaxe": syntaxe, "python_signatures": signatures,
            "python_structures": structures, "indices": indices}


def socle_commandes():
    synopsis, enveloppes = [], []
    motif = re.compile(r"^\s+(?:(-\w),?\s+)?(--[\w-]+)?")
    for nom in COMMANDES:
        if not shutil.which(nom):
            continue
        aide = subprocess.run([nom, "--help"], capture_output=True, text=True, timeout=10).stdout
        options = [{"court": m[1], "long": m[2]} for l in aide.splitlines()
                   if (m := motif.match(l)) and (m[1] or m[2])]
        if not options:
            continue
        source = f"cmd:{nom}"
        synopsis.append(ligne("commandes", source, "introspection", tache="fiche", commande=nom,
                              sortie={"options": options}))
        essais = [o["long"] for o in options if o["long"]] + ["--option-inexistante"]
        for option in essais:
            # --version court-circuite : seule l'analyse des options est testée, rien n'est modifié
            try:
                r = subprocess.run([nom, option, "--version"], capture_output=True, text=True, timeout=10)
            except subprocess.TimeoutExpired:
                continue
            sortie = {"valide": r.returncode == 0}
            synopsis.append(ligne("commandes", source, "execution", tache="valider", commande=nom,
                                  appel=[option, "--version"], sortie=sortie))
        with tempfile.TemporaryDirectory() as d:
            if subprocess.run([nom], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, timeout=10).returncode == 0:
                enveloppes.append(ligne("commandes", source, "execution", tache="envelopper",
                                        entree=nom, sortie={"id": source, "args": {}}))
    return {"commandes_synopsis": synopsis, "commandes_fonctions": enveloppes}


def socle_contexte():
    lignes = []
    for chemin in sorted(RACINE.rglob("*.py")):
        relatif = chemin.relative_to(RACINE).as_posix()
        symboles = [n.name for n in ast.parse(chemin.read_text(encoding="utf-8")).body
                    if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        for symbole in symboles:
            for demande in (symbole, symbole + "_absent"):
                lignes.append(ligne("contexte", relatif, "introspection",
                                    contexte={"fichier": relatif, "symboles": symboles},
                                    question={"existe": demande}, sortie={"existe": demande in symboles}))
    return {"contexte_projet": lignes}


def creer_pdf():
    source = "gabarit:creer_pdf"
    python, naturel, contextes, reparations, rejets = [], [], [], [], []
    titres = ["Chantier", "Rapport", "Bilan annuel", "Photos de vacances", "Inventaire", "L'atelier"]
    groupes = [["a.png"], ["photo.jpg"], ["plan.jpeg", "facade.png"], ["un.png", "deux.png", "trois.jpg"]]
    formes = ["mets {i} dans un pdf intitulé {t}", "crée le PDF {t} avec {i}",
              "fais un pdf nommé {t} à partir de {i}", "assemble {i} en un pdf titré {t}",
              "je veux un document PDF {t} contenant {i}"]
    for titre in titres:
        for images in groupes:
            cas = {"titre": titre, "images": [{"nom": n, "valide": True} for n in images], "attendu": "pdf"}
            if not executer_cas(cas):
                continue
            args = {"titre": titre, "images": images, "sortie": titre + ".pdf"}
            appel = "creer_pdf(" + ", ".join(f"{k}={v!r}" for k, v in args.items()) + ")"
            traiter(appel)
            python.append(ligne("creer_pdf", source, "execution", cle="serena.creer_pdf", demandeur="serena",
                                entree=appel, plan=[{"id": source, "args": args}]))
            for forme in formes:
                brut = forme.format(i=" et ".join(images), t=f'"{titre}"')
                masque, table = masquer(brut)
                if demasquer(masque, table) == brut or not all(n in table.values() for n in images + [titre]):
                    continue
                inverse = {v: k for k, v in table.items()}
                plan = {"titre": inverse[titre], "images": [inverse[n] for n in images], "sortie_depuis": inverse[titre]}
                naturel.append(ligne("creer_pdf", source, "execution", cle="agent.creer_pdf", demandeur="agentgy",
                                     entree=masque, plan=[{"id": source, "args": plan}]))
    for titre in titres:
        for valide, motif in ((None, "fichier_absent"), (False, "image_illisible")):
            cas = {"titre": titre, "images": [{"nom": "x.png", "valide": valide}], "attendu": "erreur"}
            if not executer_cas(cas):
                continue
            etat = {"images": [{"nom": "x.png", "present": valide is not None, "lisible": False}]}
            refus = [{"id": "refus", "args": {"motif": motif}}]
            contextes.append(ligne("creer_pdf", source, "execution", demande=f"crée le PDF {titre}",
                                   etat=etat, plan=refus))
            reparations.append(ligne("creer_pdf", source, "correction", plan_rate=source,
                                     erreur="ValueError: aucune image lisible", contexte=etat, correction=refus))
    for mauvais in ["creer_pdf()", "creer_pdf(1, [], 'a.pdf')", "creer_pdf('T', 'a.png', 'a.pdf')",
                    "creer_pdf('T', [], 'a.pdf', 'x')", "supprimer('a.png')"]:
        try:
            traiter(mauvais)
        except Refus as e:
            rejets.append(ligne("creer_pdf", source, "execution", entree=mauvais, raison=str(e)))
    return {"demandes_python": python, "demandes_naturelles": naturel, "contextes": contextes,
            "reparations": reparations, "rejets": rejets}


def main():
    evaluation = {"normaux": [], "pieges": []}
    for nom, lignes in {**socle_python(), **socle_commandes(), **socle_contexte()}.items():
        for l in lignes:
            if pour_eval(l["source"]):
                sortie = l["sortie"]
                piege = isinstance(sortie, dict) and False in (sortie.get("valide"), sortie.get("coherent"), sortie.get("existe"))
                evaluation["pieges" if piege or l.get("tache") == "localiser" else "normaux"].append(dict(l, jeu=nom))
        ecrire(f"socle/{nom}.jsonl", [l for l in lignes if not pour_eval(l["source"])])
    for nom, lignes in evaluation.items():
        ecrire(f"socle/eval/{nom}.jsonl", lignes)
    for nom, lignes in creer_pdf().items():
        ecrire(f"competences/creer_pdf/dataset/{nom}.jsonl", lignes)


if __name__ == "__main__":
    main()
