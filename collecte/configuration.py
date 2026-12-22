"""Introspection des configurations (/etc), en LECTURE SEULE.

    python3 -m collecte.configuration [--paquets] [RACINE]

Tout est lu, secrets compris : Black Ops en apprend la structure, pas les valeurs.
Un mot de passe ou une clé n'entre jamais en base (un modèle pourrait le restituer) ;
le code produit peut lire le fichier au moment d'agir.
Les fichiers réservés à root demandent : sudo python3 -m collecte.configuration
--paquets : marque les fichiers modifiés depuis l'installation (rpm -Va, lent).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import stat
import sys
import tomllib
from collections import Counter
from datetime import datetime, timezone

from introspection.etat import cmd
from moteur.masquage import masquer_secrets

from . import base

_FICHIERS_SECRETS = re.compile(
    r"(^|/)(g?shadow-?|[\w.-]*_key|[\w.-]+\.(key|keytab|psk|p12|pfx|pem)|\.env|krb5\.keytab|chap-secrets|"
    r"pap-secrets|wpa_supplicant[\w.-]*)$|(^|/)(private|system-connections|wireguard|openvpn)(/|$)|"
    r"(secret|passw(or)?d\.|credential|token)", re.I)
_CLE_SECRETE = re.compile(r"pass(word|wd|phrase)?$|_pass\b|secret|token|psk|api[_-]?key|private[_-]?key|"
                          r"credential|community|preshared", re.I)


def format_de(chemin: str, texte: str) -> str:
    if chemin.endswith(".json"):
        return "json"
    if chemin.endswith(".toml"):
        return "toml"
    if re.search(r"^\s*\[[^\]\n]+\]\s*$", texte, re.M):
        return "ini"
    return "lignes"


def _aplatir(objet, prefixe=""):
    if isinstance(objet, dict):
        for k, v in objet.items():
            yield from _aplatir(v, f"{prefixe}.{k}" if prefixe else str(k))
    elif isinstance(objet, list):
        for i, v in enumerate(objet):
            yield from _aplatir(v, f"{prefixe}[{i}]")
    else:
        yield "", prefixe, json.dumps(objet, ensure_ascii=False, default=str)


def _par_ligne(texte):
    """[section], « clé = valeur » ou « clé valeur » ; commentaires écartés."""
    section = ""
    for ligne in texte.splitlines():
        ligne = ligne.strip()
        if not ligne or ligne[0] in "#;":
            continue
        entete = re.fullmatch(r"\[(.+)\]", ligne)
        if entete:
            section = entete[1]
            continue
        m = re.match(r"([^\s=]+)(?:\s*=\s*|\s+)(.*)", ligne)
        yield (section, m[1], m[2]) if m else (section, ligne, "")


def reglages(forme: str, texte: str) -> list[tuple[str, str, str]]:
    try:
        if forme == "json":
            trouves = list(_aplatir(json.loads(texte)))
        elif forme == "toml":
            trouves = list(_aplatir(tomllib.loads(texte)))
        else:
            trouves = list(_par_ligne(texte))
    except (ValueError, RecursionError):
        trouves = list(_par_ligne(texte))
    propres = []
    for section, cle, valeur in trouves:
        if _CLE_SECRETE.search(cle):
            valeur = "<SECRET>"
        propres.append((section, masquer_secrets(cle), masquer_secrets(valeur)))
    return propres


def reglages_secrets(chemin: str, texte: str) -> list[tuple[str, str, str]]:
    """Structure d'un fichier secret : noms et états, jamais les valeurs secrètes."""
    nom = os.path.basename(chemin).rstrip("-")
    if "PRIVATE KEY-----" in texte:
        return [("", "nature", "clé privée")]
    if nom in ("shadow", "gshadow"):
        comptes = []
        for ligne in texte.splitlines():
            champs = ligne.split(":")
            if len(champs) > 1:
                etat = "vide" if not champs[1] else "verrouillé" if champs[1][0] in "!*" else "défini"
                comptes.append(("", champs[0], etat))
        return comptes
    # Sections ou « clé=valeur » : les réglages ordinaires restent lisibles (ssid, interface...).
    utiles = [l.strip() for l in texte.splitlines() if l.strip() and l.strip()[0] not in "#;"]
    if utiles and all(re.fullmatch(r"\[.+\]|[\w.-]+\s*=.*|\}|[\w.-]+=\{", l) for l in utiles):
        return reglages("lignes", texte)
    return [("", "lignes", str(len(utiles)))]  # format inconnu : rien du contenu


def _sel() -> bytes:
    """Sel local : sans lui, l'empreinte d'un secret court se devine par essais."""
    chemin = base.dossier_donnees() / "sel"
    if not chemin.exists():
        with os.fdopen(os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(os.urandom(32))
        base._rendre(chemin)
    return chemin.read_bytes()


def _fiche(db, chemin: str) -> dict:
    s = os.lstat(chemin)
    fiche = {"chemin": chemin, "droits": stat.filemode(s.st_mode), "uid": s.st_uid, "gid": s.st_gid,
             "taille": s.st_size}
    if stat.S_ISLNK(s.st_mode):
        return dict(fiche, statut="lien", cible=os.readlink(chemin))
    if not stat.S_ISREG(s.st_mode):
        return dict(fiche, statut="special")
    try:
        with open(chemin, "rb") as f:
            octets = f.read()
    except OSError:
        return dict(fiche, statut="refus")
    secret = bool(_FICHIERS_SECRETS.search(chemin)) or b"PRIVATE KEY-----" in octets
    empreinte = (hmac.new(_sel(), octets, "sha256").hexdigest() if secret
                 else hashlib.sha256(octets).hexdigest())
    try:
        texte = octets.decode("utf-8")
        if "\0" in texte:
            raise UnicodeError
    except UnicodeError:
        return dict(fiche, statut="secret" if secret else "binaire", empreinte=empreinte)
    forme = format_de(chemin, texte)
    if not db.execute("SELECT 1 FROM reglage WHERE empreinte=? LIMIT 1", (empreinte,)).fetchone():
        trouves = reglages_secrets(chemin, texte) if secret else reglages(forme, texte)
        for position, (section, cle, valeur) in enumerate(trouves):
            base.inserer(db, "reglage", {"empreinte": empreinte, "position": position, "section": section,
                                         "cle": cle, "valeur": valeur})
    return dict(fiche, statut="secret" if secret else "lu", format=forme, empreinte=empreinte)


def modifies_des_paquets() -> set[str] | None:
    """Fichiers de configuration qui diffèrent de leur paquet ; None si rpm est absent."""
    r = cmd("rpm", "-Va", "--nomtime", delai=3600, limite=sys.maxsize)
    if r["erreur"] == "absent" or (not r["ok"] and not r["sortie"]):
        return None
    return {m[1] for m in re.finditer(r"^\S+\s+c\s+(/.+)$", r["sortie"], re.M)}


def relever(db, racine: str = "/etc", paquets: bool = False) -> int:
    racine = os.path.abspath(racine)
    releve_id = base.inserer(db, "releve_config", {
        "racine": racine, "releve_le": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    modifies = modifies_des_paquets() if paquets else None
    for dossier, sous, fichiers in os.walk(racine):
        liens = [d for d in sous if os.path.islink(os.path.join(dossier, d))]
        for nom in fichiers + liens:
            chemin = os.path.join(dossier, nom)
            try:
                fiche = _fiche(db, chemin)
            except OSError:
                continue  # disparu pendant le relevé
            if modifies is not None:
                fiche["modifie_du_paquet"] = int(chemin in modifies)
            base.inserer(db, "fichier_config", {"releve_id": releve_id, **fiche})
    db.commit()
    return releve_id


def _reglages_de(db, empreinte) -> Counter:
    return Counter(db.execute("SELECT section, cle, valeur FROM reglage WHERE empreinte=?", (empreinte,)))


def changements(db, releve_id: int) -> list[str]:
    """Depuis le relevé précédent de la même racine."""
    precedent = db.execute(
        "SELECT max(id) FROM releve_config WHERE id<? AND racine=(SELECT racine FROM releve_config WHERE id=?)",
        (releve_id, releve_id)).fetchone()[0]
    if precedent is None:
        return []
    lire = lambda i: {r[0]: r[1:] for r in db.execute(
        "SELECT chemin, statut, droits, uid, gid, cible, empreinte FROM fichier_config WHERE releve_id=?", (i,))}
    avant, apres = lire(precedent), lire(releve_id)
    texte = [f"ajouté : {c}" for c in sorted(apres.keys() - avant.keys())]
    texte += [f"disparu : {c}" for c in sorted(avant.keys() - apres.keys())]
    for chemin in sorted(avant.keys() & apres.keys()):
        a, b = avant[chemin], apres[chemin]
        if a == b:
            continue
        texte.append(f"modifié : {chemin}")
        if a[1:4] != b[1:4]:
            texte.append(f"    droits {a[1]} {a[2]}:{a[3]} -> {b[1]} {b[2]}:{b[3]}")
        if a[5] != b[5]:
            x, y = _reglages_de(db, a[5]), _reglages_de(db, b[5])
            for signe, ensemble in (("-", x - y), ("+", y - x)):
                texte += [f"    {signe} [{s}] {c} {v}" for s, c, v in sorted(ensemble)]
    return texte


def resume(db, releve_id: int) -> str:
    compte = Counter(dict(db.execute(
        "SELECT statut, count(*) FROM fichier_config WHERE releve_id=? GROUP BY statut", (releve_id,))))
    texte = [f"{sum(compte.values())} entrées : " + ", ".join(f"{n} {s}" for s, n in compte.most_common())]
    for (chemin,) in db.execute("SELECT chemin FROM fichier_config WHERE releve_id=? AND statut<>'lien' "
                                "AND substr(droits,9,1)='w' ORDER BY chemin", (releve_id,)):
        texte.append(f"  modifiable par tous : {chemin}")
    diff = changements(db, releve_id)
    return "\n".join(texte + [f"{sum(not l.startswith(' ') for l in diff)} fichier(s) changé(s)"] + diff)


if __name__ == "__main__":
    autres = [a for a in sys.argv[1:] if a != "--paquets"]
    db = base.ouvrir()
    print(resume(db, relever(db, autres[0] if autres else "/etc", "--paquets" in sys.argv)))
