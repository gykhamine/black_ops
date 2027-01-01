"""Ce que Serena et l'agent attendent de /v1/chat/completions, canal par canal.

Sans Django : testable seul. Le canal est reconnu à la FORME attendue (outils fournis, format « Py: » / « Cmd: »,
commande shell, fonction à définir), pas au texte libre des rôles, que l'utilisateur peut modifier.
Rien n'est inventé : le code vient du catalogue ; ce qui est refusé est noté pour l'entraînement.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path

from moteur.admin_lecture import commande_lecture
from moteur.chaine import Refus, traiter
from moteur.cibles_agent import CANAUX, signaler, trouver
from moteur.json_agent import repondre_json
from moteur.outils import appel_bash
from moteur.reflexion import PREFIXE, conclure, observer
from moteur.resultats import issue, noter
from moteur.verif_catalogue import commande_absente

RACINE = Path(__file__).resolve().parent.parent

# Fonction que le script rendu à l'agent doit définir (engine/inference.py et statistiques d'agentgy).
ENTREES = tuple(CANAUX)

MOTS_VIDES = set("""le la les un une des de du d l et ou a au aux en dans sur pour par avec sans ce cette ces mon ma mes
je tu il nous vous qui que quoi dont comment module modules commande commandes liste python linux faire veux
the a an of to for in on with and or is are this that my how do list command""".split())


# Mots courants des demandes -> mots présents dans le socle.
SYNONYMES = {"compresser": "compression archive zip", "decompresser": "extraire archive zip",
             "dossier": "repertoire", "repertoire": "dossier", "effacer": "supprimer", "telecharger": "download http"}


def mots(texte: str) -> set[str]:
    texte = unicodedata.normalize("NFKD", (texte or "").lower()).encode("ascii", "ignore").decode()
    return {m for m in re.findall(r"[a-z0-9]{2,}", texte) if m not in MOTS_VIDES}


def _lignes(chemin: Path):
    try:
        with chemin.open(encoding="utf-8") as f:
            for ligne in f:
                if ligne.strip():
                    yield json.loads(ligne)
    except OSError:
        return


def _fiches(genre: str) -> dict[str, set[str]]:
    """nom -> mots connus, tirés du socle (jamais de eval/)."""
    fichier, prefixe = (("recherche_modules", "Py:") if genre == "module" else ("recherche_commandes", "Cmd:"))
    fiches: dict[str, set[str]] = {}
    for x in _lignes(RACINE / "socle" / "serena" / "canaux" / f"{fichier}.jsonl"):
        for nom in str(x.get("attendu", "")).splitlines():
            if nom.startswith(prefixe):
                nom = nom[len(prefixe):].strip()
                fiches.setdefault(nom, mots(nom)).update(mots(x.get("prompt", "")))
    return fiches


def chercher(genre: str, demande: str) -> str:
    """Toutes les fiches qui couvrent le plus de mots de la demande (aucun plafond)."""
    voulus = mots(demande)
    voulus |= {s for m in voulus for s in SYNONYMES.get(m, "").split()}
    scores = {nom: len(voulus & connus) for nom, connus in _fiches(genre).items()}
    meilleur = max(scores.values(), default=0)
    if not meilleur:
        raise Refus("aucun_resultat")
    prefixe = "Py:" if genre == "module" else "Cmd:"
    return "\n".join(prefixe + n for n, s in sorted(scores.items()) if s == meilleur)


def texte_de(message: dict) -> str:
    contenu = message.get("content")
    if isinstance(contenu, list):  # format OpenAI en parties
        contenu = "".join(p.get("text", "") for p in contenu if isinstance(p, dict))
    if not isinstance(contenu, str):
        raise Refus("messages_invalides")
    return contenu


def demande_citee(prompt: str) -> str:
    """La demande seule, extraite des gabarits de Serena et de l'agent (DEMANDE ... : "…")."""
    trouves = re.findall(r'(?:DEMANDE|REQUEST)[^:\n]*:\s*"(.*?)"[ \t]*(?:\n|$)', prompt, re.S)
    return (trouves[-1] if trouves else prompt).strip()


def reconnaitre(corps: dict) -> str:
    messages = corps.get("messages") or []
    systeme = "\n".join(texte_de(m) for m in messages if m.get("role") == "system")
    dernier = texte_de(messages[-1])
    if corps.get("tools"):
        return "outil_rendu" if messages[-1].get("role") == "tool" else "agent"
    if "Py:" in systeme:
        return "modules"
    if "Cmd:" in systeme:
        return "commandes"
    if re.search(r"commande shell exacte|exact shell command", dernier, re.I):
        return "terminal"
    if any(f"{e}" in dernier for e in ENTREES):
        return "script_agent"
    if "```json" in dernier:
        return "json"
    return "autre"


def _appel_systeme(demande: str, cle: str, client: str) -> str:
    """Code Python du modèle de demande ou de la compétence, déjà vérifié.

    Avec BLACKOPS_CHANTIER=1 : plan, routeur, experts et essai dans le bac (orchestrateur/chef.py).
    """
    if os.environ.get("BLACKOPS_CHANTIER") != "1":
        return traiter(demande, cle)
    from orchestrateur.chef import resoudre
    resultat = resoudre(demande, client)
    if not resultat.ok:
        raise Refus(resultat.motif.split(" : ")[0])
    if resultat.langage != "python":
        raise Refus("demande_non_reconnue")
    return resultat.code


def repondre(corps: dict, client: str) -> dict:
    """Retourne le message « assistant » attendu ; lève Refus sinon."""
    messages = corps.get("messages")
    if not isinstance(messages, list) or not messages or not all(isinstance(m, dict) for m in messages):
        raise Refus("messages_invalides")
    canal = reconnaitre(corps)
    dernier = texte_de(messages[-1])
    cle = {"serena": "serena.creer_pdf", "agentgy": "agent.creer_pdf"}[client]

    if canal == "outil_rendu":
        # Serena boucle tant qu'il y a des appels d'outil : le résultat rendu CLÔT le tour.
        return _apres_outil(messages, client, dernier)
    if canal == "modules":
        return {"role": "assistant", "content": chercher("module", demande_citee(dernier))}
    if canal == "commandes":
        return {"role": "assistant", "content": chercher("commande", demande_citee(dernier))}

    if canal == "script_agent":
        entree = next(e for e in ENTREES if e in dernier)
        demande = demande_citee(dernier)
        if echec := _CORRECTION.search(dernier):
            signaler(client, demande, entree, "echec", echec.group(1))
        return {"role": "assistant", "content": f"```python\n{trouver(demande, entree, client)}```"}

    if canal == "json":
        return {"role": "assistant", "content": repondre_json(dernier, demande_citee(dernier))}

    commande = commande_lecture(demande_citee(dernier)) if canal in ("terminal", "agent", "autre") else None
    if commande and commande_absente(commande):
        raise Refus("absent_du_catalogue")
    if commande and canal != "agent":
        return {"role": "assistant", "content": f"```bash\n{commande}\n```"}
    if commande:
        if "bash" not in {(t.get("function") or {}).get("name") for t in corps["tools"]}:
            raise Refus("outil_indisponible")
        return {"role": "assistant", "content": "", "tool_calls": [{
            "id": f"bo{len(messages)}", "type": "function",
            "function": {"name": "bash", "arguments": json.dumps({"command": commande})}}]}

    code = _appel_systeme(demande_citee(dernier), cle, client) if canal in ("terminal", "agent", "autre") else None
    if canal == "agent":
        if "bash" not in {(t.get("function") or {}).get("name") for t in corps["tools"]}:
            raise Refus("outil_indisponible")
        return {"role": "assistant", "content": "", "tool_calls": [appel_bash(code, f"bo{len(messages)}")]}
    if canal == "terminal":
        commande = json.loads(appel_bash(code)["function"]["arguments"])["command"]
        return {"role": "assistant", "content": f"```bash\n{commande}\n```"}
    if canal == "autre":
        return {"role": "assistant", "content": f"```python\n{code}```"}
    raise Refus("modele_indisponible")


# Bloc que l'agent ajoute à sa demande quand le script précédent a échoué.
_CORRECTION = re.compile(r"CORRECTION[^\n]*(?:ÉCHOUÉ|ECHOUE|FAILED)[^\n]*\n(.*?)\n(?:Tu DOIS|Tu dois|Corrige|You MUST|Fix)", re.S)


def _apres_outil(messages: list[dict], client: str, rendu: str) -> dict:
    """Observer le résultat ; s'il échoue, une observation en lecture seule puis la conclusion."""
    i = max((i for i, m in enumerate(messages) if m.get("tool_calls")), default=None)
    appel = str(messages[i]["tool_calls"][0].get("id", "")) if i is not None else ""
    if appel.startswith(PREFIXE):  # retour de l'observation : l'échec d'origine la précède
        echec = next((texte_de(m) for m in reversed(messages[:i]) if m.get("role") == "tool"), "")
        return {"role": "assistant", "content": conclure(echec, rendu)}
    noter(messages, client, demande_citee)
    if not appel.startswith("bo") or issue(rendu) != "echec":
        return {"role": "assistant", "content": rendu}
    if observation := observer(rendu, len(messages)):
        return {"role": "assistant", "content": "", "tool_calls": [observation]}
    return {"role": "assistant", "content": conclure(rendu)}


def noter_non_servie(corps: dict, client: str, motif: str) -> None:
    """Garde la demande refusée (donnees/, privé) : c'est la liste de ce qu'il reste à apprendre."""
    try:
        dossier = Path(os.environ.get("BLACKOPS_DONNEES") or RACINE / "donnees")
        dossier.mkdir(parents=True, exist_ok=True)
        dossier.chmod(0o700)
        ligne = {"client": client, "canal": reconnaitre(corps), "motif": motif,
                 "demande": demande_citee(texte_de(corps["messages"][-1]))}
        chemin = dossier / "non_servies.jsonl"
        with os.fdopen(os.open(chemin, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except (OSError, Refus, KeyError, IndexError, TypeError, AttributeError):
        return  # la note ne doit jamais changer la réponse
