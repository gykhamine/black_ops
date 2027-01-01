"""Catalogue géant : tout ce qui est réellement présent (modules, commandes, système, journaux).

    python3 -m collecte.catalogue_geant                  # tout ; reprend où il s'était arrêté
    python3 -m collecte.catalogue_geant modules shutil   # certains modules et leurs sous-modules
    python3 -m collecte.catalogue_geant commandes [nom …]
    python3 -m collecte.catalogue_geant systeme          # GNOME, D-Bus, services, réseau, configurations, noyau
    python3 -m collecte.catalogue_geant journaux
    ajouter --tout pour reconstruire même ce qui n'a pas changé

Sortie : donnees/catalogue/. Les « description » restent vides ; celles remplies ensuite sont conservées.
Les imports et les --help se font dans le bac à sable ; sans bac, ils ne sont pas lancés.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import bac_a_sable, base, var

VERSION = "1"  # à augmenter si le format change : tout est alors reconstruit
DOSSIERS_BIN = ("/usr/bin", "/usr/sbin", "/usr/local/bin", "/usr/local/sbin")
PARTIES = ("fonctions", "classes", "attributs", "variantes")


def racine() -> Path:
    d = base.dossier_donnees() / "catalogue"
    d.mkdir(exist_ok=True)
    return d


def _nom_dossier(nom: str) -> str:
    propre = re.sub(r"[^\w.+@-]", "_", nom).lstrip(".") or "_"
    if propre == nom and len(propre) <= 120:
        return propre
    return f"{propre[:100]}-{hashlib.sha256(nom.encode()).hexdigest()[:8]}"


def _empreinte(chemin: str | None) -> str:
    try:
        s = os.stat(chemin)
        trace = f"{chemin}|{s.st_size}|{s.st_mtime_ns}"
    except (OSError, TypeError, ValueError):
        trace = str(chemin)
    return hashlib.sha256(f"{VERSION}|{base.env_hash()}|{trace}".encode()).hexdigest()[:16]


def _lire_json(chemin: Path) -> dict:
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _lire_lignes(chemin: Path) -> list[dict]:
    try:
        return [json.loads(l) for l in chemin.read_text(encoding="utf-8").split("\n") if l]
    except (OSError, ValueError):
        return []


def _ecrire(chemin: Path, contenu: str) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    partiel = chemin.with_name(chemin.name + ".partiel")
    partiel.write_text(contenu, encoding="utf-8", errors="replace")
    partiel.replace(chemin)


def _descriptions(objet, connues: dict, reprendre: bool, cle: str = "") -> None:
    """reprendre=False : note les descriptions remplies ; True : les remet."""
    if isinstance(objet, list):
        for x in objet:
            _descriptions(x, connues, reprendre, cle)
    elif isinstance(objet, dict):
        cle = objet.get("id") or (f"{cle}/{objet['nom']}" if "nom" in objet else cle)
        if "description" in objet:
            if reprendre:
                objet["description"] = connues.get(cle, objet["description"])
            elif objet["description"]:
                connues[cle] = objet["description"]
        for v in objet.values():
            if isinstance(v, (dict, list)):
                _descriptions(v, connues, reprendre, cle)


def _ecrire_lignes(chemin: Path, lignes: list[dict]) -> None:
    connues: dict = {}
    _descriptions(_lire_lignes(chemin), connues, False)
    _descriptions(lignes, connues, True)
    _ecrire(chemin, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes))


def _sonde(demande: dict, delai: float) -> dict:
    try:
        code, sortie, erreur = bac_a_sable.lancer(json.dumps(demande), delai, script="sonde_catalogue.py")
    except subprocess.TimeoutExpired:
        return {"echec": "delai_depasse"}
    marque = "@@RESULTAT@@"
    if marque not in sortie:
        return {"echec": f"bac : code {code} : {erreur[-300:]}"}
    return json.loads(sortie.rsplit(marque, 1)[1])


# --- modules -----------------------------------------------------------------

def un_module(nom: str, origine: str | None, tout: bool) -> tuple[str, dict]:
    dossier = racine() / "modules" / _nom_dossier(nom)
    empreinte = _empreinte(origine)
    ancien = _lire_json(dossier / "module.json")
    if not tout and ancien.get("empreinte") == empreinte:
        return "inchange", ancien.get("sous_modules", {})
    r = _sonde({"action": "module", "nom": nom}, 60)
    fiche = {"id": f"py:{nom}", "nom": nom, "empreinte": empreinte, "origine": origine,
             "etat": "echec" if "echec" in r else "ok", "erreur": r.get("echec"),
             "fichier": r.get("fichier"), "version": r.get("version"),
             "sous_modules": r.get("sous_modules", {}), "description": ""}
    if "echec" not in r:
        for partie in PARTIES:
            _ecrire_lignes(dossier / f"{partie}.jsonl", r[partie])
        fiche["nombres"] = {p: len(r[p]) for p in PARTIES}
    connue = ancien.get("description")
    fiche["description"] = connue or ""
    _ecrire(dossier / "module.json", json.dumps(fiche, ensure_ascii=False, indent=1))
    return fiche["etat"], fiche["sous_modules"]


def modules(noms: list[str] | None = None, tout: bool = False) -> dict:
    presents = _sonde({"action": "lister"}, 120)
    if "echec" in presents:
        raise RuntimeError(presents["echec"])
    presents = presents["modules"]
    file = {n: presents.get(n) for n in noms} if noms else presents
    compte = {"ok": 0, "echec": 0, "inchange": 0}
    vus: set[str] = set()
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
        while file:  # un niveau de paquets à la fois, sans limite de profondeur
            vus |= file.keys()
            taches = [pool.submit(un_module, n, o, tout) for n, o in file.items()]
            file = {}
            for i, t in enumerate(as_completed(taches), 1):
                etat, sous = t.result()
                compte[etat] += 1
                file.update({n: o for n, o in sous.items() if n not in vus})
                if i % 100 == 0:
                    print(f"  {i}/{len(taches)} modules", flush=True)
    return compte


# --- commandes ---------------------------------------------------------------

def _options(texte: str) -> list[str]:
    return sorted(set(re.findall(r"(?<![\w-])(--?[A-Za-z0-9?][\w-]*)", texte)))


def _sous_commandes(aide: str) -> list[str]:
    """Lignes en retrait sous un titre « Commands » (heuristique)."""
    trouves, dedans = set(), False
    for ligne in aide.splitlines():
        if re.match(r"\S.*(commands|commandes)\b.*:?\s*$", ligne, re.I):
            dedans = True
        elif ligne and not ligne[0].isspace():
            dedans = False
        elif dedans and (m := re.match(r"\s{1,8}([a-z][\w-]+)(\s{2,}|\s*$)", ligne)):
            trouves.add(m.group(1))
    return sorted(trouves)


def pages_man() -> dict[str, Path]:
    pages = {}
    for section in ("man1", "man8"):
        for p in Path("/usr/share/man", section).glob("*"):
            pages.setdefault(re.sub(r"\.\d\w*(\.gz)?$", "", p.name), p)
    return pages


def _lire_man(page: Path | None) -> tuple[list[str], str]:
    """(options, section « exit status »), lues sans rien exécuter."""
    if page is None:
        return [], ""
    try:
        ouvrir = gzip.open if page.suffix == ".gz" else open
        with ouvrir(page, "rt", encoding="utf-8", errors="replace") as f:
            brut = f.read(2_000_000)
    except (OSError, EOFError):
        return [], ""
    net = re.sub(r"\\f(\[[^\]]*\]|\(..|.)", "", brut).replace("\\-", "-").replace("\\&", "")
    m = re.search(r'^\.S[Hh] +"?(EXIT STATUS|EXIT CODES?|RETURN VALUES?|DIAGNOSTICS)"?\s*\n(.*?)(?=^\.S[Hh]|\Z)',
                  net, re.M | re.S | re.I)
    retours = "\n".join(re.sub(r"^\.\w+ ?", "", l) for l in m.group(2).splitlines()).strip() if m else ""
    # lignes de macros d'option (.B, .BR, .IP, .It Fl) et texte courant
    net = re.sub(r"^\.It +Fl +", "-", net, flags=re.M)
    return _options(net), retours


def executables(dossiers=DOSSIERS_BIN) -> dict[str, str]:
    trouves = {}
    for d in dossiers:
        try:
            for e in os.scandir(d):
                if e.is_file() and os.access(e.path, os.X_OK):
                    trouves.setdefault(e.name, e.path)
        except OSError:
            continue
    return trouves


def une_commande(nom: str, chemin: str, page: Path | None, bac: bool, tout: bool) -> str:
    fichier = racine() / "commandes" / _nom_dossier(nom) / "commande.json"
    empreinte = _empreinte(chemin) + _empreinte(str(page)) + str(int(bac))
    ancien = _lire_json(fichier)
    if not tout and ancien.get("empreinte") == empreinte:
        return "inchange"
    r = _sonde({"action": "aide", "nom": chemin}, 30) if bac else {"echec": "bac_indisponible"}
    aide = r.get("aide", "")
    options_man, retours = _lire_man(page)
    fiche = {"id": f"cmd:{nom}", "nom": nom, "chemin": chemin, "empreinte": empreinte,
             "options": [{"nom": o, "dans_aide": o in _options(aide), "dans_man": o in options_man,
                          "description": ""} for o in sorted(set(_options(aide)) | set(options_man))],
             "sous_commandes": [{"nom": s, "description": ""} for s in _sous_commandes(aide)],
             "retours": {"man": retours, "code_de_help": r.get("code_retour")},
             "aide": aide, "erreur": r.get("echec") or r.get("erreur"), "description": ""}
    connues: dict = {}
    _descriptions(ancien, connues, False)
    _descriptions(fiche, connues, True)
    _ecrire(fichier, json.dumps(fiche, ensure_ascii=False, indent=1))
    return "echec" if fiche["erreur"] else "ok"


def commandes(noms: list[str] | None = None, tout: bool = False) -> dict:
    try:
        bac = bool(bac_a_sable.isolation())
    except bac_a_sable.BacIndisponible as e:
        print(f"--help non lancé : {e}")
        bac = False
    # dans le bac, seul /usr est visible : un lien vers /etc/alternatives est résolu avant
    presents = {n: os.path.realpath(c) if os.path.islink(c) and "/etc/" in os.readlink(c) else c
                for n, c in executables().items()}
    if noms:
        presents = {n: c for n, c in presents.items() if n in noms}
    pages = pages_man()
    compte = {"ok": 0, "echec": 0, "inchange": 0}
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
        taches = [pool.submit(une_commande, n, c, pages.get(n), bac, tout) for n, c in presents.items()]
        for i, t in enumerate(as_completed(taches), 1):
            compte[t.result()] += 1
            if i % 200 == 0:
                print(f"  {i}/{len(taches)} commandes", flush=True)
    return compte


# --- journaux et retours observés --------------------------------------------

def journaux(relever: bool = True) -> dict:
    db = base.ouvrir()
    try:
        if relever:
            var.relever(db)
        sources: dict[str, list] = {}
        for source, gabarit, priorite, nombre in db.execute(
                "SELECT source, gabarit, priorite, max(nombre) FROM evenement_var "
                "GROUP BY source, gabarit, priorite ORDER BY source, gabarit"):
            sources.setdefault(source, []).append(
                {"id": f"log:{source}:{hashlib.sha256(gabarit.encode()).hexdigest()[:12]}:{priorite}",
                 "gabarit": gabarit, "priorite": priorite, "nombre": nombre, "description": ""})
        for source, lignes in sources.items():
            _ecrire_lignes(racine() / "journaux" / f"{_nom_dossier(source)}.jsonl", lignes)
        # ce que les essais ont réellement renvoyé
        retours = [{"id": a, "issue": i, "exception": e, "code_retour": c, "fois": n, "description": ""}
                   for a, i, e, c, n in db.execute(
                       "SELECT action_id, issue, exception, code_retour, count(*) FROM essai "
                       "GROUP BY action_id, issue, exception, code_retour ORDER BY action_id")]
        uniques = {}
        for x in retours:
            x["id"] = f"{x['id']}:{x['issue']}:{x['exception']}:{x['code_retour']}"
            uniques[x["id"]] = x
        _ecrire_lignes(racine() / "retours_observes.jsonl", list(uniques.values()))
        return {"sources": len(sources), "messages": sum(map(len, sources.values())), "retours": len(uniques)}
    finally:
        db.close()


# --- système : GNOME, D-Bus, services, réseau, configurations, noyau, /var ----

_VOLATILES = {"id", "releve_id", "releve_le", "nombre", "age_jours", "duree_ms"}
_AILLEURS = {"evenement_var", "essai"}  # déjà versées par journaux()


def relever_systeme(db) -> None:
    """Tous les relevés existants ; celui qui échoue est signalé et n'arrête pas les autres."""
    for nom in ("contexte", "services", "reseau", "configuration", "noyau", "gnome"):
        try:
            importlib.import_module(f"{__package__}.{nom}").relever(db)
            db.commit()
        except Exception as e:  # pas de systemd, pas de session graphique…
            db.rollback()
            print(f"  {nom} non relevé : {type(e).__name__}: {e}")


def systeme(relever: bool = True) -> dict:
    """Un fichier par table d'observation, dernier relevé seulement."""
    db = base.ouvrir()
    try:
        if relever:
            relever_systeme(db)
        compte = {}
        for table in base.TABLES:
            if table in _AILLEURS:
                continue
            colonnes = [c[1] for c in db.execute(f"PRAGMA table_info({table})")]
            filtre = f" WHERE releve_id=(SELECT max(releve_id) FROM {table})" if "releve_id" in colonnes else ""
            lignes = {}
            for valeurs in db.execute(f"SELECT * FROM {table}{filtre}"):
                x = dict(zip(colonnes, valeurs))
                stable = json.dumps({k: v for k, v in x.items() if k not in _VOLATILES},
                                    sort_keys=True, default=str)
                cle = f"{table}:{hashlib.sha256(stable.encode()).hexdigest()[:16]}"
                if "id" in x:
                    x["ref"] = x.pop("id")
                lignes[cle] = {**x, "id": cle, "description": ""}
            if lignes:
                _ecrire_lignes(racine() / "systeme" / f"{table}.jsonl", list(lignes.values()))
                compte[table] = len(lignes)
        return compte
    finally:
        db.close()


def construire(tout: bool = False) -> None:
    for titre, partie in (("modules", modules), ("commandes", commandes)):
        try:
            print(f"catalogue {titre} : {partie(tout=tout)}", flush=True)
        except (bac_a_sable.BacIndisponible, RuntimeError) as e:
            print(f"catalogue {titre} non construit : {e}")
    print(f"catalogue système : {systeme()}")
    print(f"catalogue journaux : {journaux()}")


def main(args: list[str]) -> None:
    tout = "--tout" in args
    args = [a for a in args if a != "--tout"]
    if not args:
        construire(tout)
    elif args[0] == "modules":
        print(modules(args[1:] or None, tout))
    elif args[0] == "commandes":
        print(commandes(args[1:] or None, tout))
    elif args[0] == "journaux":
        print(journaux())
    elif args[0] == "systeme":
        print(systeme())
    else:
        sys.exit(__doc__)
    print(racine())


if __name__ == "__main__":
    main(sys.argv[1:])
