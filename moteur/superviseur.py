"""Black Ops propose, le superviseur décide. Rien ne s'exécute sans lui.

    python3 -m moteur.superviseur proposer           relève les services et propose
    python3 -m moteur.superviseur liste
    python3 -m moteur.superviseur voir N
    python3 -m moteur.superviseur accepter N
    python3 -m moteur.superviseur refuser N "motif"
    python3 -m moteur.superviseur executer N         (acceptée, au terminal, après « oui »)
"""
from __future__ import annotations

import re
import subprocess
import sys
from datetime import datetime, timezone

from collecte import base, services
from moteur.masquage import masquer_secrets
from moteur.verificateur import verifier_syntaxe
from securite.audit_code import auditer_blanc

NOM_SUR = re.compile(r"^[A-Za-z0-9:_.@\\-]+\.service$")
# Les relancer peut couper la session ou la machine : diagnostic seulement.
SENSIBLES = re.compile(r"^(systemd-|dbus|gdm|sddm|lightdm|display-manager|user@|NetworkManager|polkit|sshd)")
# Premier motif trouvé dans le journal ; « relancer » : un redémarrage a-t-il une chance de suffire ?
CAUSES = (
    (r"avc:\s+denied|selinux", "refus SELinux", False),
    (r"polkit|not authorized", "refus Polkit", False),
    (r"permission denied|operation not permitted", "permission refusée", False),
    (r"address already in use", "port déjà occupé", False),
    (r"no such file or directory|does not exist", "fichier ou dossier absent", False),
    (r"syntax error|parse error|invalid (configuration|option|argument)|unknown directive",
     "configuration invalide", False),
    (r"out of memory|oom-kill|cannot allocate memory", "mémoire insuffisante", True),
    (r"dependency failed", "dépendance en échec", False),
    (r"timed? ?out", "délai dépassé", True),
)


class Refus(Exception):
    pass


def cause(journal: str, resultat: str) -> tuple[str, bool]:
    for motif, nom, relancer in CAUSES:
        if re.search(motif, journal, re.I):
            return nom, relancer
    if resultat == "oom-kill":
        return "mémoire insuffisante", True
    return "cause non reconnue", False


def _code(nom: str, commandes: list[list[str]]) -> str:
    lignes = [f"    subprocess.run({c!r}, check={'restart' in c})" for c in commandes]
    code = "import subprocess\n\n\ndef agir():\n" + "\n".join(lignes) + "\n\n\nagir()\n"
    if verifier_syntaxe(code) or auditer_blanc(code, {"subprocess"}):
        raise Refus("code_rejete")
    return code


def rediger(nom: str, portee: str, pourquoi: str, relancer: bool) -> tuple[str, str]:
    """(genre, code Python). Le nom d'unité est vérifié avant d'entrer dans le code."""
    if not NOM_SUR.match(nom) or nom.startswith("-"):
        raise Refus("nom_invalide")
    p = ["--user"] if portee == "utilisateur" else []
    status = ["systemctl", *p, "status", "--no-pager", "--", nom]
    if relancer and not SENSIBLES.match(nom):
        return "action", _code(nom, [["systemctl", *p, "restart", "--", nom], status])
    return "diagnostic", _code(nom, [status, ["journalctl", *p, "-b", "--no-pager", "-u", nom]])


def _exercice(db, nom: str) -> tuple[str, str, str] | None:
    """Service d'exercice et modèles actifs : (cause, genre, code). Sinon None : les règles décident."""
    from entrainement import actions, causes
    from exercices import episode, reparations, services as exercices
    try:
        ex = exercices.de_nom(nom)
    except exercices.Interdit:
        return None
    if not ex.reference.exists():
        return None
    _, vu = episode.observer(db, ex)
    pourquoi = causes.predire("causes", vu)
    if pourquoi in (None, causes.INCONNUE):
        return None
    action = causes.predire("actions", actions._avec_cause(vu, pourquoi))
    if action in (None, causes.INCONNUE, "rien"):
        return None
    return pourquoi, "action", reparations.code(action, ex)


def proposer(db, releve_id: int) -> int:
    """Une proposition par service en échec ou qui boucle. Les anciennes non décidées sont périmées."""
    portee = db.execute("SELECT portee FROM releve_services WHERE id=?", (releve_id,)).fetchone()[0]
    db.execute("UPDATE proposition SET decision='perimee' WHERE decision='en_attente' AND releve_id IN "
               "(SELECT id FROM releve_services WHERE portee=?)", (portee,))
    n = 0
    malades = db.execute("SELECT nom, etat, resultat, nrestarts FROM service WHERE releve_id=? "
                         "AND etat IN ('en_echec','en_redemarrage') ORDER BY nom", (releve_id,)).fetchall()
    for nom, etat, resultat, nrestarts in malades:
        journal = "\n".join(l[0] for l in db.execute(
            "SELECT message FROM service_journal WHERE releve_id=? AND service=?", (releve_id, nom)))
        pourquoi, relancer = cause(journal, resultat)
        # Un service qui redémarre en boucle : le relancer n'apporte rien.
        if portee == "utilisateur" and nom.startswith("bo-exercice-"):
            appris = _exercice(db, nom)
            if appris:
                pourquoi, genre, code = appris
                base.inserer(db, "proposition", {
                    "releve_id": releve_id, "service": nom,
                    "constat": f"{etat} (résultat {resultat}, {nrestarts} redémarrages auto)",
                    "cause": pourquoi, "genre": genre, "code": code,
                    "cree_le": datetime.now(timezone.utc).isoformat(timespec="seconds")})
                n += 1
                continue
        try:
            genre, code = rediger(nom, portee, pourquoi, relancer and etat == "en_echec")
        except Refus:
            continue
        base.inserer(db, "proposition", {
            "releve_id": releve_id, "service": nom,
            "constat": f"{etat} (résultat {resultat}, {nrestarts} redémarrages auto)",
            "cause": pourquoi, "genre": genre, "code": code,
            "cree_le": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        n += 1
    db.commit()
    return n


def decider(db, numero: int, decision: str, motif: str | None = None) -> None:
    r = db.execute("UPDATE proposition SET decision=?, motif=?, decide_le=? WHERE id=? AND decision='en_attente'",
                   (decision, motif, datetime.now(timezone.utc).isoformat(timespec="seconds"), numero))
    if not r.rowcount:
        raise Refus("proposition absente ou déjà décidée")
    db.commit()


def executer(db, numero: int) -> int:
    """Exécute le code accepté, puis relève l'état obtenu : c'est l'exemple à apprendre."""
    ligne = db.execute(
        "SELECT p.code, p.service, r.portee FROM proposition p JOIN releve_services r ON r.id=p.releve_id "
        "WHERE p.id=? AND p.decision='acceptee'", (numero,)).fetchone()
    if not ligne:
        raise Refus("seule une proposition acceptée s'exécute, et une seule fois")
    code, nom, portee = ligne
    try:
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                           errors="replace", timeout=120)
        retour, sortie = r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        retour, sortie = -1, "délai dépassé"
    apres = services.relever(db, portee == "utilisateur")
    etat = db.execute("SELECT etat FROM service WHERE releve_id=? AND nom=?", (apres, nom)).fetchone()
    db.execute("UPDATE proposition SET decision='executee', code_retour=?, sortie=?, etat_apres=? WHERE id=?",
               (retour, masquer_secrets(sortie), etat[0] if etat else None, numero))
    db.commit()
    return retour


def main(argv: list[str]) -> int:
    db = base.ouvrir()
    match argv:
        case ["proposer", *options]:
            releve_id = services.relever(db, "--user" in options)
            print(services.resume(db, releve_id))
            print(f"{proposer(db, releve_id)} proposition(s)")
        case ["liste"]:
            for r in db.execute("SELECT id, decision, genre, service, cause FROM proposition "
                                "WHERE decision IN ('en_attente','acceptee') ORDER BY id"):
                print(*r, sep=" | ")
        case ["voir", n]:
            r = db.execute("SELECT service, constat, cause, genre, decision, code, sortie, etat_apres "
                           "FROM proposition WHERE id=?", (int(n),)).fetchone()
            if not r:
                raise Refus("proposition absente")
            print(f"{r[0]} : {r[1]}\ncause probable : {r[2]}\n{r[3]}, {r[4]}\n\n{r[5]}")
            if r[4] == "executee":
                print(f"{r[6]}\nétat après : {r[7]}")
        case ["accepter", n]:
            decider(db, int(n), "acceptee")
        case ["refuser", n, motif]:
            decider(db, int(n), "refusee", motif)
        case ["executer", n]:
            main(["voir", n])
            if not sys.stdin.isatty() or input("Exécuter ce code ? (oui/non) ") != "oui":
                raise Refus("non confirmé : à lancer au terminal")
            print("code retour", executer(db, int(n)))
            main(["voir", n])
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Refus, services.SystemdIndisponible) as e:
        sys.exit(str(e))
