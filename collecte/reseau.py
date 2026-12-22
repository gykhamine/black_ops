"""Introspection du réseau, des bus et des entrées/sorties, en LECTURE SEULE.

    python3 -m collecte.reseau        relève, puis dit ce qui a changé depuis le relevé précédent

Sans sudo : une sonde interdite est notée « refus », une sonde sans outil « absent ».
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from introspection.etat import cmd
from moteur.masquage import masquer_secrets

from . import base

FICHIERS = {"resolv": "/etc/resolv.conf", "hosts": "/etc/hosts", "trafic": "/proc/net/dev",
            "disques": "/proc/diskstats"}
VOLATILES = {"trafic", "disques"}  # compteurs : gardés pour l'apprentissage, hors comparaison
# Identifiants de la carte SIM et du modem : jamais en base.
_IDENTIFIANTS = re.compile(r"imei|imsi|iccid|equipment-identifier|own\b|numbers?|device-identifier|eid", re.I)


def _lignes(texte: str) -> list[tuple[str, str]]:
    """Une ligne utile = un élément."""
    return [(l.strip(), "present") for l in texte.splitlines() if l.strip() and not l.lstrip().startswith("#")]


def _adresses(texte):
    for i in json.loads(texte):
        yield i["ifname"], f"etat={i.get('operstate')}"
        yield i["ifname"], f"mac={i.get('address')}"
        for a in i.get("addr_info", []):
            yield i["ifname"], f"adresse={a.get('local')}/{a.get('prefixlen')}"


def _routes(texte):
    for r in json.loads(texte):
        yield f"{r.get('dst')} {r.get('dev')}", f"via={r.get('gateway')}"


def _voisins(texte):
    """Table ARP/NDP : adresse IP -> adresse matérielle."""
    for v in json.loads(texte):
        if v.get("lladdr"):
            yield f"{v.get('dst')} {v.get('dev')}", v["lladdr"]


def _nft(texte):
    for objet in json.loads(texte).get("nftables", []):
        regle = objet.get("rule")
        if regle:
            expression = [e for e in regle.get("expr", []) if "counter" not in e]
            yield (f"{regle.get('family')} {regle.get('table')} {regle.get('chain')} {regle.get('handle')}",
                   json.dumps(expression, sort_keys=True))


def _iptables(texte):
    """Sans les compteurs ni les commentaires ; la table précède chaque règle."""
    table = ""
    for ligne, etat in _lignes(texte):
        ligne = re.sub(r"\s*\[\d+:\d+\]", "", ligne)
        if ligne.startswith("*"):
            table = ligne[1:]
        elif ligne != "COMMIT":
            yield f"{table} {ligne}", etat


def _ports(texte):
    for ligne in texte.splitlines():
        champs = ligne.split()
        if len(champs) > 4:
            yield f"{champs[0]} {champs[4]}", "ecoute"


def _bus_dbus(texte):
    """Noms de service seulement : les « :1.42 » changent sans cesse."""
    for ligne in texte.splitlines():
        champs = ligne.split()
        if champs and not champs[0].startswith(":"):
            yield champs[0], "present"


def _compteurs_reseau(texte):
    for ligne in texte.splitlines()[2:]:
        interface, _, reste = ligne.partition(":")
        v = reste.split()
        if len(v) >= 16:
            for nom, i in (("octets_recus", 0), ("erreurs_recues", 2), ("rejets_recus", 3),
                           ("octets_emis", 8), ("erreurs_emises", 10), ("rejets_emis", 11)):
                yield interface.strip(), f"{nom}={v[i]}"


def _compteurs_disques(texte):
    for ligne in texte.splitlines():
        v = ligne.split()
        if len(v) > 9:
            yield v[2], f"secteurs_lus={v[5]}"
            yield v[2], f"secteurs_ecrits={v[9]}"


SONDES = {
    "adresses": (("ip", "-j", "addr"), _adresses),
    "routes": (("ip", "-j", "route", "show", "table", "all"), _routes),
    "arp": (("ip", "-j", "neigh"), _voisins),
    "resolvectl": (("resolvectl", "status", "--no-pager"), _lignes),
    "nftables": (("nft", "-j", "list", "ruleset"), _nft),
    "iptables": (("iptables-save",), _iptables),
    "ip6tables": (("ip6tables-save",), _iptables),
    "firewalld": (("firewall-cmd", "--list-all-zones"), _lignes),
    "ports": (("ss", "-H", "-tuln"), _ports),
    "dbus": (("busctl", "list", "--no-legend", "--no-pager"), _bus_dbus),
    "pci": (("lspci", "-mm"), _lignes),
    "usb": (("lsusb",), _lignes),
    "nm_appareils": (("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"), _lignes),
    "nm_connexions": (("nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "connection", "show"), _lignes),
}
_LECTEURS = {"resolv": _lignes, "hosts": _lignes, "trafic": _compteurs_reseau, "disques": _compteurs_disques}


def _commande(args):
    """(statut, sortie ou motif)."""
    r = cmd(*args, delai=60, limite=sys.maxsize)
    if r["erreur"] == "absent":
        return "absent", ""
    return ("ok", r["sortie"]) if r["ok"] else ("refus", r["erreur"])


def _modems():
    statut, liste = _commande(("mmcli", "-L"))
    if statut != "ok":
        return statut, liste, []
    elements = []
    for numero in re.findall(r"/Modem/(\d+)", liste):
        statut, fiche = _commande(("mmcli", "-m", numero, "-K"))
        if statut != "ok":
            return statut, fiche, []
        for ligne in fiche.splitlines():
            cle, _, valeur = (p.strip() for p in ligne.partition(":"))
            if valeur and valeur != "--" and not _IDENTIFIANTS.search(cle) and "signal" not in cle:
                elements.append((f"modem{numero} {cle}", valeur))
    return "ok", "", elements


def _lire(sonde, args_ou_fichier, lecteur):
    """(statut, détail, éléments) ; une sortie illisible est un refus, pas un vide."""
    if sonde in FICHIERS:
        try:
            statut, sortie = "ok", Path(FICHIERS[sonde]).read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return "absent", "", []
        except OSError as e:
            return "refus", str(e), []
    else:
        statut, sortie = _commande(args_ou_fichier)
    if statut != "ok":
        return statut, sortie, []
    try:
        return "ok", "", list(lecteur(sortie))
    except (ValueError, KeyError, TypeError, AttributeError):
        return "refus", "sortie non reconnue", []


def relever(db) -> int:
    try:
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        boot_id = None
    releve_id = base.inserer(db, "releve_reseau", {
        "boot_id": boot_id, "releve_le": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    resultats = {nom: _lire(nom, args, lecteur) for nom, (args, lecteur) in SONDES.items()}
    resultats.update({nom: _lire(nom, None, lecteur) for nom, lecteur in _LECTEURS.items()})
    resultats["modems"] = _modems()
    for sonde, (statut, detail, elements) in resultats.items():
        base.inserer(db, "sonde_reseau", {"releve_id": releve_id, "sonde": sonde, "statut": statut,
                                          "detail": masquer_secrets(detail.strip())})
        for cle, valeur in elements:
            base.inserer(db, "element_reseau", {"releve_id": releve_id, "sonde": sonde,
                                                "cle": masquer_secrets(cle), "valeur": masquer_secrets(valeur)})
    db.commit()
    return releve_id


def changements(db, releve_id: int) -> list[tuple[str, str, str, str]]:
    """(sonde, 'ajoute'|'disparu', clé, valeur). Seulement les sondes réussies les deux fois."""
    precedent = db.execute("SELECT max(id) FROM releve_reseau WHERE id<?", (releve_id,)).fetchone()[0]
    if precedent is None:
        return []
    ok = lambda i: {r[0] for r in db.execute(
        "SELECT sonde FROM sonde_reseau WHERE releve_id=? AND statut='ok'", (i,))}
    comparables = (ok(releve_id) & ok(precedent)) - VOLATILES
    lire = lambda i: {r for r in db.execute(
        "SELECT sonde, cle, valeur FROM element_reseau WHERE releve_id=?", (i,)) if r[0] in comparables}
    avant, apres = lire(precedent), lire(releve_id)
    return sorted([(s, "ajoute", c, v) for s, c, v in apres - avant]
                  + [(s, "disparu", c, v) for s, c, v in avant - apres])


def resume(db, releve_id: int) -> str:
    texte = []
    for sonde, statut, n in db.execute(
            "SELECT s.sonde, s.statut, count(e.cle) FROM sonde_reseau s LEFT JOIN element_reseau e "
            "ON e.releve_id=s.releve_id AND e.sonde=s.sonde WHERE s.releve_id=? GROUP BY s.sonde "
            "ORDER BY s.sonde", (releve_id,)):
        texte.append(f"  {sonde:14} {statut:7} {n if statut == 'ok' else ''}")
    diff = changements(db, releve_id)
    texte.append(f"{len(diff)} changement(s)")
    texte += [f"  {s} {sens} : {c} {v}" for s, sens, c, v in diff]
    return "\n".join(texte)


if __name__ == "__main__":
    db = base.ouvrir()
    print(resume(db, relever(db)))
