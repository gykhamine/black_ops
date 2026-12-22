"""Suivre une erreur d'exécution et en faire une ontologie (bibliothèque standard seulement)."""
from __future__ import annotations

import ast
import errno
import re

CADRE = re.compile(r'^  File "(?P<fichier>.+)", line (?P<ligne>\d+)(?:, in (?P<fonction>.+))?$')
FINALE = re.compile(r"^(?P<type>[A-Za-z_][\w.]*)(?:: (?P<message>.*))?$")
LIENS = {"The above exception was the direct cause of the following exception:": "cause_directe",
         "During handling of the above exception, another exception occurred:": "pendant_traitement"}


def lire_traceback(texte: str) -> list[dict]:
    """Une entrée par exception, dans l'ordre d'affichage (la première est l'origine de la chaîne)."""
    blocs, courant, lien = [], None, None
    for l in texte.splitlines():
        if l.strip() in LIENS:
            lien = LIENS[l.strip()]
        elif l.startswith("Traceback (most recent call last):"):
            courant = {"cadres": [], "type": None, "message": "", "lien": lien}
        elif m := CADRE.match(l):
            if courant is None:  # SyntaxError du script lancé : pas d'en-tête
                courant = {"cadres": [], "type": None, "message": "", "lien": lien}
            courant["cadres"].append({"fichier": m["fichier"], "ligne": int(m["ligne"]),
                                      "fonction": m["fonction"], "code": ""})
        elif courant and courant["cadres"] and l.startswith("    "):
            if not courant["cadres"][-1]["code"] and set(l.strip()) - set("^~"):
                courant["cadres"][-1]["code"] = l.strip()
        elif courant and l and not l.startswith(" ") and (m := FINALE.match(l)):
            courant.update(type=m["type"], message=m["message"] or "")
            blocs.append(courant)
            courant, lien = None, None
    return blocs


def erreur_systeme(type_: str, message: str) -> dict | None:
    """Famille système d'une exception : errno, chemin, commande, code de retour."""
    if m := re.match(r"\[Errno (\d+)\] (.*?)(?:: '(.*)')?$", message):
        n = int(m[1])
        return {"famille": "errno", "errno": n, "nom": errno.errorcode.get(n), "cible": m[3]}
    if type_.endswith("CalledProcessError"):
        m = re.match(r"Command '(.*)' returned non-zero exit status (\d+)", message)
        return {"famille": "code_retour", "commande": m[1], "code": int(m[2])} if m else None
    if type_.endswith("TimeoutExpired"):
        m = re.match(r"Command '(.*)' timed out after ([\d.]+) seconds", message)
        return {"famille": "delai", "commande": m[1], "secondes": float(m[2])} if m else None
    return None


def suivre(sortie_erreur: str) -> dict:
    """Du texte de stderr au point à corriger : dernier cadre du projet (/projet/) de l'exception d'origine."""
    chaine = lire_traceback(sortie_erreur)
    if not chaine:
        return {"erreur": None}
    finale, origine = chaine[-1], chaine[0]
    du_projet = [c for c in origine["cadres"] if c["fichier"].startswith("/projet/")]
    return {
        "erreur": finale["type"], "message": finale["message"],
        "origine": {"type": origine["type"], "message": origine["message"]},
        "liens": [b["lien"] for b in chaine[1:]],
        "parcours": [f"{c['fichier']}:{c['ligne']} {c['fonction']}" for c in origine["cadres"]],
        "a_corriger": du_projet[-1] if du_projet else None,
        "systeme": erreur_systeme(origine["type"], origine["message"]),
    }


def ontologie_projet(fichiers: dict[str, str]) -> dict:
    """Décrit un projet : modules, fonctions, imports, appels, commandes système. Arêtes [sujet, relation, objet]."""
    noeuds, aretes, arbres = {"projet": "projet"}, set(), {}
    for nom, code in sorted(fichiers.items()):
        if not nom.endswith(".py"):
            noeuds[nom] = "fichier"
            aretes.add(("projet", "contient", nom))
            continue
        module = nom[:-3]
        noeuds[module] = "module"
        aretes.add(("projet", "contient", module))
        try:
            arbres[module] = ast.parse(code)
        except SyntaxError:
            noeuds[module] = "module_illisible"
    definis = {(m, f.name) for m, a in arbres.items() for f in a.body if isinstance(f, ast.FunctionDef)}
    for module, arbre in arbres.items():
        importes = {}
        for n in ast.walk(arbre):
            if isinstance(n, ast.Import):
                for a in n.names:
                    importes[a.asname or a.name] = a.name
            elif isinstance(n, ast.ImportFrom):
                for a in n.names:
                    importes[a.asname or a.name] = f"{n.module}.{a.name}"
        for cible in importes.values():
            racine = cible.split(".")[0]
            noeuds.setdefault(racine, "module_externe")
            aretes.add((module, "importe", racine))
        for f in [x for x in arbre.body if isinstance(x, ast.FunctionDef)]:
            fid = f"{module}.{f.name}"
            noeuds[fid] = "fonction"
            aretes.add((module, "definit", fid))
            for n in ast.walk(f):
                if not isinstance(n, ast.Call):
                    continue
                t = n.func
                if isinstance(t, ast.Name) and (module, t.id) in definis:
                    aretes.add((fid, "appelle", f"{module}.{t.id}"))
                elif isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name):
                    cible = importes.get(t.value.id)
                    if (cible, t.attr) in definis:
                        aretes.add((fid, "appelle", f"{cible}.{t.attr}"))
                    elif cible == "subprocess" and n.args and isinstance(n.args[0], ast.List) and n.args[0].elts:
                        c = n.args[0].elts[0]
                        if isinstance(c, ast.Constant):
                            noeuds[f"commande:{c.value}"] = "commande_systeme"
                            aretes.add((fid, "execute", f"commande:{c.value}"))
    return {"noeuds": noeuds, "aretes": sorted(map(list, aretes))}


def differences(avant: dict, apres: dict) -> list[str]:
    return sorted(k for k in avant.keys() | apres.keys() if avant.get(k) != apres.get(k))


def evolution(avant: dict, apres: dict) -> dict:
    """Compare deux exécutions {code, env, suivi} : ce qui a changé, et l'effet sur le travail."""
    code, env = differences(avant["code"], apres["code"]), differences(avant["env"], apres["env"])
    a, b = avant["suivi"]["erreur"], apres["suivi"]["erreur"]
    lieu = lambda s: ((s.get("a_corriger") or {}).get("fichier"), (s.get("a_corriger") or {}).get("fonction"))
    if a is None and b is None:
        effet = "reste_reussi"
    elif b is None:
        effet = "resolu"
    elif a is None:
        effet = "regression"
    elif (a, lieu(avant["suivi"])) == (b, lieu(apres["suivi"])):
        effet = "erreur_persiste"
    else:
        effet = "nouvelle_erreur"
    cause = ("code_et_environnement" if code and env else "code" if code else
             "environnement" if env else "aucun_changement")
    return {"effet": effet, "changement": cause, "fichiers_modifies": code, "environnement_modifie": env,
            "erreur_avant": a, "erreur_apres": b}
