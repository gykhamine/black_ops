"""Demandes d'administration courantes -> commande en LECTURE SEULE.

Ce sont des règles, pas un modèle. La phrase entière doit correspondre : au moindre
mot en trop (« supprime », « écris une fonction qui… »), rien n'est rendu.
"""
from __future__ import annotations

import re
import unicodedata

_DEBUT = (r"(?:(?:peux tu |tu peux )?(?:liste|lister|affiche|afficher|montre|montrer|voir|donne|donner|verifie|verifier)"
          r"(?: moi)? )?(?:(?:les|la|le|l|mes|quels sont les|quelle est la|quel est le) )?")
_FIN = r"(?: (?:du systeme|de la machine|sur la machine|actuellement|en ce moment))?"
_SERVICE = r"(?P<s>[a-z0-9][a-z0-9@._-]*)"

# (motif sur la phrase sans accents, commande)
_REGLES = [(re.compile(_DEBUT + m + _FIN), c) for m, c in (
    (r"services? (?:en echec|en erreur|qui ont echoue|plantes?)", "systemctl --failed --no-pager"),
    (r"services? (?:actifs?|en cours|qui tournent)", "systemctl list-units --type=service --state=running --no-pager"),
    (r"ports? (?:ouverts?|en ecoute|a l ecoute)", "ss -tulnp"),
    (r"(?:espace|place) (?:disque|libre)(?: restante?)?|(?:occupation|utilisation) (?:du|des) disques?", "df -h"),
    (r"(?:memoire|ram) (?:libre|disponible|utilisee)|(?:utilisation|etat) de la (?:memoire|ram)", "free -h"),
    (r"(?:quel |quels )?(?:service|processus|programme)s? (?:qui )?(?:consomme|consomment|utilise|utilisent) le plus (?:de )?(?:memoire|ram)", "ps -eo pid,unit,comm,rss --sort=-rss | head -n 11"),
    (r"(?:quel |quels )?(?:service|processus|programme)s? (?:qui )?(?:consomme|consomment|utilise|utilisent) le plus (?:de |le )?(?:cpu|processeur)", "ps -eo pid,unit,comm,%cpu --sort=-%cpu | head -n 11"),
    (r"(?:adresses? ip|interfaces? reseau)", "ip -brief address"),
    (r"version du noyau", "uname -r"),
    (r"erreurs? (?:du journal|recentes?|du demarrage)", "journalctl -b -p err --no-pager -n 50"),
    (r"(?:etat|statut|status) (?:du service |de )" + _SERVICE, "systemctl status --no-pager -- {s}"),
    (r"(?:journal|journaux|logs?) (?:du service |de )" + _SERVICE, "journalctl -u {s} --no-pager -n 50"),
    (r"pourquoi (?:le service )?" + _SERVICE + r" (?:ne demarre pas|ne marche pas|ne fonctionne pas|a echoue|plante)",
     "systemctl status --no-pager -- {s}; journalctl -u {s} --no-pager -n 50"),
)]


def normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFKD", (texte or "").lower()).encode("ascii", "ignore").decode()
    t = re.sub(r"['’]", " ", t)
    return " ".join(t.split()).strip(" ?!.")


def commande_lecture(demande: str) -> str | None:
    phrase = normaliser(demande)
    for motif, commande in _REGLES:
        m = motif.fullmatch(phrase)
        if m:
            return commande.format(**m.groupdict())
    return None
