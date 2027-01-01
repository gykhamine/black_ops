"""Sonde lancée DANS le bac (stdin : JSON ; stdout : JSON après la marque).

Autonome (-I) : bibliothèque standard seulement. Toutes les « description » restent vides.
"""
import ast
import contextlib
import importlib
import importlib.util
import inspect
import io
import json
import os
import pkgutil
import subprocess
import sys

MARQUE = "@@RESULTAT@@"
SIMPLES = (bool, int, float, str, bytes, type(None))


def origine(nom, chercheur=None):
    try:
        spec = chercheur.find_spec(nom) if chercheur else importlib.util.find_spec(nom)
        return spec.origin if spec else None
    except BaseException:
        return None


def lister_modules():
    vus = {n: "built-in" for n in sys.builtin_module_names if n != "__main__"}
    for m in pkgutil.iter_modules():
        if m.name != "__main__" and m.name not in vus:
            vus[m.name] = origine(m.name)
    return vus


def texte(v):
    try:
        return repr(v).split(" at 0x")[0][:300]
    except BaseException:
        return "<illisible>"


def nom_type(v):
    return str(getattr(v, "__qualname__", v))


def parametres(objet):
    try:
        sig = inspect.signature(objet)
    except BaseException:
        return None, [], None
    params = [{"nom": p.name, "genre": p.kind.name,
               "requis": p.default is p.empty and not p.kind.name.startswith("VAR_"),
               "type": None if p.annotation is p.empty else texte(p.annotation),
               "defaut": None if p.default is p.empty else texte(p.default), "description": ""}
              for p in sig.parameters.values()]
    retour = None if sig.return_annotation is sig.empty else texte(sig.return_annotation)
    return str(sig).split(" at 0x")[0], params, retour


def formes(nom, params):
    """Variantes d'appel déduites de la signature : minimale, puis chaque option ajoutée."""
    def ecrire(p):
        if p["genre"] == "POSITIONAL_ONLY" or (p["genre"] == "POSITIONAL_OR_KEYWORD" and p["requis"]):
            return p["nom"]
        if p["genre"] == "VAR_POSITIONAL":
            return "*" + p["nom"]
        if p["genre"] == "VAR_KEYWORD":
            return "**" + p["nom"]
        return f"{p['nom']}={p['nom']}"
    base = [ecrire(p) for p in params if p["requis"]]
    sorties = [f"{nom}({', '.join(base)})"]
    sorties += [f"{nom}({', '.join(base + [ecrire(p)])})" for p in params if not p["requis"]]
    return sorties


def lire_source(mod):
    """(levées par fonction, attributs d'instance par classe), lus dans le source."""
    levees, instances = {}, {}
    try:
        arbre = ast.parse(inspect.getsource(mod))
    except BaseException:
        return levees, instances

    def visiter(noeud, prefixe):
        for n in ast.iter_child_nodes(noeud):
            if isinstance(n, ast.ClassDef):
                noms = {c.attr for c in ast.walk(n) if isinstance(c, ast.Attribute)
                        and isinstance(c.ctx, ast.Store) and getattr(c.value, "id", "") == "self"}
                instances[prefixe + n.name] = sorted(noms)
                visiter(n, prefixe + n.name + ".")
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                trouves = set()
                for r in ast.walk(n):
                    if isinstance(r, ast.Raise) and r.exc is not None:
                        cible = r.exc.func if isinstance(r.exc, ast.Call) else r.exc
                        trouves.add(ast.unparse(cible))
                levees[prefixe + n.name] = sorted(trouves)
            else:
                visiter(n, prefixe)
    visiter(arbre, "")
    return levees, instances


def sonder(module):
    mod = importlib.import_module(module)
    levees, instances = lire_source(mod)
    r = {"fonctions": [], "classes": [], "attributs": [], "variantes": [], "sous_modules": {},
         "fichier": getattr(mod, "__file__", None), "version": texte(getattr(mod, "__version__", None))}

    def fiche(nom, objet, genre):
        signature, params, retour = parametres(objet)
        f = {"id": f"py:{module}.{nom}", "nom": nom, "genre": genre, "prive": nom.split(".")[-1].startswith("_"),
             "origine": str(getattr(objet, "__module__", None)), "signature": signature, "params": params,
             "retour": retour, "leve": levees.get(nom, []), "description": ""}
        if signature is not None:
            r["variantes"].append({"id": f["id"], "formes": formes(f"{module}.{nom}", params)})
        return f

    def attribut(nom, objet, genre="attribut"):
        a = {"id": f"py:{module}.{nom}", "nom": nom, "genre": genre, "type": type(objet).__name__, "description": ""}
        if isinstance(objet, SIMPLES):
            a["valeur"] = texte(objet)
        return a

    for nom in dir(mod):
        if nom.startswith("__"):
            continue
        try:
            objet = getattr(mod, nom)
        except BaseException:
            continue
        if inspect.ismodule(objet):
            continue
        if inspect.isclass(objet):
            c = fiche(nom, objet, "classe")
            c.update(bases=[nom_type(b) for b in objet.__bases__], methodes=[], proprietes=[],
                     attributs=[], attributs_instance=instances.get(nom, []))
            for membre in dir(objet):
                if membre.startswith("__"):
                    continue
                try:
                    brut = inspect.getattr_static(objet, membre)
                    chemin = f"{nom}.{membre}"
                    if isinstance(brut, property) or inspect.isdatadescriptor(brut):
                        c["proprietes"].append(attribut(chemin, brut, "propriete"))
                        continue
                    genre = ("methode_statique" if isinstance(brut, staticmethod)
                             else "methode_classe" if isinstance(brut, classmethod) else "methode")
                    valeur = getattr(objet, membre)
                    if callable(valeur):
                        c["methodes"].append(fiche(chemin, valeur, genre))
                    else:
                        c["attributs"].append(attribut(chemin, valeur))
                except BaseException:
                    continue
            r["classes"].append(c)
        elif callable(objet):
            r["fonctions"].append(fiche(nom, objet, "fonction"))
        else:
            r["attributs"].append(attribut(nom, objet))

    chemins = list(getattr(mod, "__path__", []))
    if chemins:
        for m in pkgutil.iter_modules(chemins):
            if m.name != "__main__":
                r["sous_modules"][f"{module}.{m.name}"] = origine(f"{module}.{m.name}", m.module_finder)
    return r


def aide(commande):
    try:
        p = subprocess.run([commande, "--help"], capture_output=True, text=True, errors="replace",
                           timeout=8, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"aide": "", "code_retour": None, "delai_depasse": True}
    except OSError as e:
        return {"aide": "", "code_retour": None, "erreur": type(e).__name__}
    return {"aide": (p.stdout or p.stderr)[:200000], "code_retour": p.returncode}


def main():
    demande = json.load(sys.stdin)
    os.chdir("/travail" if os.path.isdir("/travail") else "/tmp")
    vrai = sys.stdout
    # un module qui écrit à l'import ne doit pas casser la réponse
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        try:
            if demande["action"] == "lister":
                r = {"modules": lister_modules()}
            elif demande["action"] == "module":
                r = sonder(demande["nom"])
            else:
                r = aide(demande["nom"])
        except BaseException as e:
            r = {"echec": f"{type(e).__name__}: {e}"[:500]}
    try:
        sortie = json.dumps(r, default=str)
    except BaseException as e:
        sortie = json.dumps({"echec": f"{type(e).__name__}: {e}"[:500]})
    vrai.write("\n" + MARQUE + sortie + "\n")
    vrai.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
