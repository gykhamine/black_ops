"""Liste blanche des actions et variations à essayer (README_PLAN.md, étape 3).

Chaque action déclare le rôle de ses paramètres ; les scénarios en sont déduits.
Rien n'est exécuté parce qu'il a été découvert : seulement ce qui est écrit ici.

Rôles : fichier, dossier, zip, tar (source à préparer) ; nouveau (destination) ;
commande (nom cherché) ; texte.
"""
from __future__ import annotations

EXT = {"fichier": ".txt", "dossier": "", "zip": ".zip", "tar": ".tar", "nouveau": ""}


def _a(params: dict, effets: str = "lit", fixes: dict | None = None) -> dict:
    return {"params": params, "effets": effets, "fixes": fixes or {}}


ACTIONS = {
    "shutil": {
        "copy": _a({"src": "fichier", "dst": "nouveau"}, "lit,ecrit"),
        "copy2": _a({"src": "fichier", "dst": "nouveau"}, "lit,ecrit"),
        "copyfile": _a({"src": "fichier", "dst": "nouveau"}, "lit,ecrit"),
        "copytree": _a({"src": "dossier", "dst": "nouveau"}, "lit,ecrit"),
        "move": _a({"src": "fichier", "dst": "nouveau"}, "lit,ecrit,supprime"),
        "rmtree": _a({"path": "dossier"}, "supprime"),
        "which": _a({"cmd": "commande"}),
        "disk_usage": _a({"path": "dossier"}),
        "make_archive": _a({"base_name": "nouveau", "format": "texte", "root_dir": "dossier"}, "lit,ecrit",
                           {"format": "zip"}),
        "unpack_archive": _a({"filename": "zip", "extract_dir": "nouveau"}, "lit,ecrit"),
    },
    "os": {
        "mkdir": _a({"path": "nouveau"}, "ecrit"),
        "makedirs": _a({"name": "nouveau"}, "ecrit"),
        "remove": _a({"path": "fichier"}, "supprime"),
        "rmdir": _a({"path": "dossier"}, "supprime"),
        "rename": _a({"src": "fichier", "dst": "nouveau"}, "ecrit,supprime"),
        "replace": _a({"src": "fichier", "dst": "nouveau"}, "ecrit,supprime"),
        "listdir": _a({"path": "dossier"}),
        "stat": _a({"path": "fichier"}),
    },
    "pathlib": {
        "Path.mkdir": _a({"self": "nouveau"}, "ecrit"),
        "Path.touch": _a({"self": "nouveau"}, "ecrit"),
        "Path.unlink": _a({"self": "fichier"}, "supprime"),
        "Path.rmdir": _a({"self": "dossier"}, "supprime"),
        "Path.rename": _a({"self": "fichier", "target": "nouveau"}, "ecrit,supprime"),
        "Path.read_text": _a({"self": "fichier"}),
        "Path.write_text": _a({"self": "nouveau", "data": "texte"}, "ecrit", {"data": "abc"}),
        "Path.stat": _a({"self": "fichier"}),
    },
    "zipfile": {
        "ZipFile": _a({"file": "zip"}),
        "is_zipfile": _a({"filename": "zip"}),
    },
    "tarfile": {
        "open": _a({"name": "tar"}),
        "is_tarfile": _a({"name": "tar"}),
    },
    "tempfile": {
        "mkdtemp": _a({"dir": "dossier"}, "ecrit"),
        "mkstemp": _a({"dir": "dossier"}, "ecrit"),
        "TemporaryFile": _a({"dir": "dossier"}, "ecrit"),
    },
}

# Commandes en lecture seule (étape 6).
COMMANDES = {
    "df": {"description": "espace disque", "options": ["-P"], "chemin": True},
    "du": {"description": "taille d'un dossier", "options": ["-s"], "chemin": True},
    "ls": {"description": "lister un dossier", "options": ["-la"], "chemin": True},
    "cat": {"description": "afficher un fichier", "options": [], "chemin": True},
    "stat": {"description": "état d'un fichier", "options": [], "chemin": True},
    "wc": {"description": "compter les lignes", "options": ["-l"], "chemin": True},
    "head": {"description": "début d'un fichier", "options": ["-n1"], "chemin": True},
    "id": {"description": "identité", "options": [], "chemin": False},
}

NOMS = {"simple": "a", "espaces": "mon dossier", "accents": "été_données", "profond": "x/y/z"}


def effets(action_id: str) -> str:
    if action_id.startswith("cmd:"):
        return "lit"
    module, _, nom = action_id[3:].partition(".")
    return ACTIONS.get(module, {}).get(nom, {}).get("effets", "inconnu")


def _source(params: dict):
    return next((n for n, r in params.items() if r in ("fichier", "dossier", "zip", "tar", "commande")), None)


def _essai(module: str, nom: str, spec: dict, scenario: str, base: str) -> dict | None:
    params = spec["params"]
    source = _source(params)
    dest = next((n for n, r in params.items() if r == "nouveau"), None)
    cree = dest is not None
    args, prepa = {}, []
    for n, role in params.items():
        if n in spec["fixes"]:
            args[n] = spec["fixes"][n]
        elif role == "commande":
            args[n] = "python3"
        elif role == "nouveau":
            args[n] = f"sortie/{base}_dest"
            prepa.append(["dossier", "sortie"])
        else:
            args[n] = f"entree/{base}{EXT[role]}"
            prepa.append(["dossier", "entree"] if role != "dossier" else ["dossier", args[n]])
            if role != "dossier":
                prepa.append([role, args[n]])

    if scenario == "parametre_manquant":
        requis = source if source else dest
        args.pop(requis, None)
    elif scenario == "parametre_inconnu":
        args["option_inexistante"] = True
    elif scenario == "mauvais_type":
        args[source or dest] = [3.5]
    elif scenario == "source_absente":
        if not source:
            return None
        args[source] = "python_inexistant" if params[source] == "commande" else f"entree/absent_{base}{EXT[params[source]]}"
    elif scenario == "destination_existante_fichier":
        if not cree:
            return None
        prepa.append(["fichier", args[dest]])
    elif scenario == "destination_existante_dossier":
        if not cree:
            return None
        prepa.append(["dossier", args[dest]])
        prepa.append(["fichier", args[dest] + "/present.txt"])
    elif scenario == "lecture_seule":
        cible = args.get(dest) or args.get(source)
        if not cible or (source and params[source] == "commande"):
            return None
        prepa.append(["lecture_seule", cible.rsplit("/", 1)[0]])
    elif scenario == "type_inverse":  # dossier à la place d'un fichier, et inversement
        if not source or params[source] == "commande":
            return None
        chemin = args[source]
        prepa = [p for p in prepa if p[1] != chemin]
        if params[source] == "dossier":
            prepa.append(["fichier", chemin])
        else:
            prepa += [["dossier", chemin], ["fichier", chemin + "/dedans.txt"]]
    elif scenario == "source_contenu_invalide":
        if not source or params[source] not in ("zip", "tar"):
            return None
        prepa = [p for p in prepa if p[1] != args[source]] + [["fichier", args[source], "pas une archive"]]

    return {"type": "python", "module": module, "nom": nom, "action_id": f"py:{module}.{nom}",
            "args": args, "preparation": prepa, "source": source, "dest": dest,
            "source_est_chemin": bool(source) and params[source] != "commande"}


SCENARIOS = ("nominal", "parametre_manquant", "parametre_inconnu", "mauvais_type", "source_absente",
             "destination_existante_fichier", "destination_existante_dossier", "lecture_seule",
             "type_inverse", "source_contenu_invalide")


def pour_commandes() -> list[dict]:
    essais = []
    for nom, c in COMMANDES.items():
        for variante, base in NOMS.items():
            chemin = f"entree/{base}.txt"
            cas = {
                "nominal": (c["options"], [chemin] if c["chemin"] else [], [["fichier", chemin]]),
                "option_invalide": (["--option-inexistante"], [], []),
                "source_absente": (c["options"], ["entree/absent_" + base] if c["chemin"] else ["absent_" + base], []),
            }
            if c["chemin"]:
                cas["lecture_interdite"] = (c["options"], ["prive/f.txt"], [["fichier", "prive/f.txt"], ["sans_droits", "prive"]])
            for scenario, (options, chemins, prepa) in cas.items():
                essais.append({"type": "commande", "nom": nom, "action_id": f"cmd:{nom}",
                               "scenario": f"{scenario}/{variante}",
                               "args": {"options": options, "chemins": chemins}, "preparation": prepa,
                               "source": None, "dest": None})
    return essais


def pour_module(module: str) -> list[dict]:
    if module == "commandes":
        return pour_commandes()
    if module not in ACTIONS:
        raise ValueError(f"module hors liste blanche : {module} (connus : {', '.join(ACTIONS)}, commandes)")
    essais = []
    for nom, spec in ACTIONS[module].items():
        if spec.get("appris"):
            continue
        for scenario in SCENARIOS:
            for variante, base in NOMS.items():
                e = _essai(module, nom, spec, scenario, base)
                if e:
                    essais.append(dict(e, scenario=f"{scenario}/{variante}"))
    return essais
