"""Un essai DANS le bac (stdin : JSON ; stdout : JSON après la marque).

Autonome : lancé avec -I, il n'importe que la bibliothèque standard.
"""
import importlib
import inspect
import json
import os
import pathlib
import resource
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile

MARQUE = "@@RESULTAT@@"


def preparer(etapes):
    for genre, chemin, *reste in etapes:
        p = pathlib.Path(chemin)
        p.parent.mkdir(parents=True, exist_ok=True)
        if genre == "fichier":
            p.write_text(reste[0] if reste else "contenu\n", encoding="utf-8")
        elif genre == "dossier":
            p.mkdir(exist_ok=True)
        elif genre == "zip":
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("a.txt", "a")
        elif genre == "tar":
            pathlib.Path("_m.txt").write_text("a")
            with tarfile.open(p, "w") as t:
                t.add("_m.txt", "a.txt")
            os.remove("_m.txt")
        elif genre == "lecture_seule":
            p.mkdir(exist_ok=True)
            os.chmod(p, 0o500)
        elif genre == "sans_droits":
            os.chmod(p, 0)


def etat():
    vu = {}
    for racine, dossiers, fichiers in os.walk("."):
        for nom in dossiers + fichiers:
            chemin = os.path.join(racine, nom)
            s = os.lstat(chemin)
            vu[chemin] = (s.st_mode, s.st_size if nom in fichiers else 0)
    return vu


def observer(essai, args):
    """Colonnes connues AVANT l'exécution."""
    source = args.get(essai.get("source"))
    dest = args.get(essai.get("dest"))
    r = {"source_existe": None, "source_type": None, "dest_existe": None, "parent_ecrivable": None,
         "disque_libre_octets": shutil.disk_usage(".").free}
    if isinstance(source, str) and essai.get("source_est_chemin", True):
        r["source_existe"] = int(os.path.exists(source))
        r["source_type"] = "dossier" if os.path.isdir(source) else "fichier" if os.path.isfile(source) else "absent"
    if isinstance(dest, str):
        r["dest_existe"] = int(os.path.exists(dest))
    cible = dest if isinstance(dest, str) else source
    if isinstance(cible, str):
        parent = os.path.dirname(os.path.abspath(cible))
        while not os.path.isdir(parent):
            parent = os.path.dirname(parent)
        r["parent_ecrivable"] = int(os.access(parent, os.W_OK))
    return r


def trouver(module, nom):
    objet = importlib.import_module(module)
    for partie in nom.split("."):
        objet = getattr(objet, partie)
    return objet


def appeler(essai, args, r):
    fonction = trouver(essai["module"], essai["nom"])
    args = dict(args)
    positionnels, nommes = [], {}
    if "self" in args:
        positionnels.append(pathlib.Path(args.pop("self")))
    try:
        parametres = inspect.signature(fonction).parameters
    except (TypeError, ValueError):
        parametres = {}
    requis = [n for n, p in parametres.items() if p.default is p.empty
              and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)]
    presents = set(essai["args"])
    ouvert = any(p.kind == p.VAR_KEYWORD for p in parametres.values())
    r["nb_requis_manquants"] = sum(n not in presents for n in requis)
    r["nb_args_inconnus"] = 0 if ouvert or not parametres else sum(n not in parametres for n in presents)
    for nom, valeur in args.items():
        p = parametres.get(nom)
        if p is not None and p.kind == p.POSITIONAL_ONLY:
            positionnels.append(valeur)
        else:
            nommes[nom] = valeur
    resultat = fonction(*positionnels, **nommes)
    if hasattr(resultat, "__next__"):
        list(resultat)
    if hasattr(resultat, "close"):
        resultat.close()


def main():
    essai = json.load(sys.stdin)
    os.umask(0o022)
    for limite, valeur in ((resource.RLIMIT_AS, 500 << 20), (resource.RLIMIT_FSIZE, 32 << 20),
                           (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(limite, (valeur, valeur))
    os.chdir("/travail")
    os.mkdir("d")
    os.chdir("d")
    preparer(essai.get("preparation", []))
    args = essai["args"]
    r = observer(essai, args)
    avant = etat()
    debut = time.perf_counter()
    if essai["type"] == "commande":
        ligne = [essai["nom"], *args.get("options", []), *args.get("chemins", [])]
        p = subprocess.run(ligne, capture_output=True, text=True, errors="replace", timeout=20)
        r.update(nb_requis_manquants=0, nb_args_inconnus=0, code_retour=p.returncode, stderr=p.stderr)
        if args.get("options") == ["--help"]:
            r["aide"] = p.stdout
    else:
        try:
            appeler(essai, args, r)
            r["code_retour"] = 0
        except BaseException as e:  # l'issue est justement ce que l'on observe
            r.update(code_retour=1, exception=type(e).__name__, message=str(e),
                     errno=getattr(e, "errno", None))
    r["duree_ms"] = (time.perf_counter() - debut) * 1000
    apres = etat()
    r["delta_etat"] = json.dumps({
        "crees": len(apres.keys() - avant.keys()),
        "supprimes": len(avant.keys() - apres.keys()),
        "modifies": sum(avant[k] != apres[k] for k in avant.keys() & apres.keys()),
    })
    sys.stdout.flush()
    print("\n" + MARQUE + json.dumps(r))


if __name__ == "__main__":
    main()
