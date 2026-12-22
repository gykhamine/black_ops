"""Services `--user` créés pour l'exercice. Rien d'autre n'est jamais modifié.

Chaque service est un petit serveur local : il lit sa configuration, écoute un port et répond son nom.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from collecte import base

PREFIXE = "bo-exercice-"
NOM = re.compile(r"^bo-exercice-[a-z0-9]+\.service$")
# variante -> (port, nom du fichier de configuration, nom du programme)
VARIANTES = {
    "alpha": (47101, "config.json", "serveur.py"), "bravo": (47102, "reglages.json", "service.py"),
    "charlie": (47103, "app.json", "app.py"), "delta": (47104, "conf.json", "demon.py"),
    "echo": (47105, "options.json", "ecoute.py"), "foxtrot": (47106, "params.json", "relais.py"),
    "golf": (47107, "site.json", "portail.py"), "hotel": (47108, "base.json", "guichet.py"),
}
PROGRAMME = '''import json, socket, sys
with open(sys.argv[1], encoding="utf-8") as f:
    conf = json.load(f)
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(conf["port"])))
s.listen()
while True:
    c, _ = s.accept()
    c.sendall(conf["nom"].encode())
    c.close()
'''


class Interdit(Exception):
    pass


@dataclass(frozen=True)
class Exercice:
    variante: str

    def __post_init__(self):
        if self.variante not in VARIANTES:
            raise Interdit(f"variante inconnue : {self.variante}")

    @property
    def nom(self) -> str:
        return f"{PREFIXE}{self.variante}.service"

    @property
    def dossier(self) -> Path:
        racine = os.environ.get("BLACKOPS_EXERCICES")
        if not racine:  # en root, un dossier que le service peut lire sans droits spéciaux
            racine = "/var/lib/blackops/exercices" if os.geteuid() == 0 else base.dossier_donnees().resolve() / "exercices"
        return Path(racine) / self.variante

    @property
    def unite(self) -> Path:
        racine = os.environ.get("BLACKOPS_UNITES") or Path.home() / ".config" / "systemd" / "user"
        return Path(racine) / self.nom

    @property
    def config(self) -> Path:
        return self.dossier / VARIANTES[self.variante][1]

    @property
    def programme(self) -> Path:
        return self.dossier / VARIANTES[self.variante][2]

    @property
    def reference(self) -> Path:
        return self.dossier / "reference.json"


def de_nom(nom: str) -> Exercice:
    if not NOM.match(nom):
        raise Interdit(f"hors des services d'exercice : {nom}")
    return Exercice(nom[len(PREFIXE):-len(".service")])


def preparer_root() -> None:
    """En root : le gestionnaire --user de root, démarré au besoin."""
    if os.geteuid() == 0:
        os.environ.setdefault("XDG_RUNTIME_DIR", "/run/user/0")
        subprocess.run(["systemctl", "start", "user@0.service"], capture_output=True, timeout=60)


def systemctl(*args: str) -> int:
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, timeout=60).returncode


def relancer(ex: Exercice) -> None:
    """Redémarre et note l'instant, pour ne lire que le journal de ce démarrage."""
    (ex.dossier / "depuis").write_text(str(int(time.time())))
    systemctl("daemon-reload")
    systemctl("reset-failed", "--", ex.nom)
    systemctl("restart", "--", ex.nom)
    time.sleep(float(os.environ.get("BLACKOPS_ATTENTE", "1.5")))


def repond(port: int) -> str:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1) as c:
            c.settimeout(1)
            return c.recv(100).decode(errors="replace")
    except OSError:
        return ""


def sain(ex: Exercice) -> bool:
    try:
        port = json.loads(ex.config.read_text(encoding="utf-8"))["port"]
    except (OSError, ValueError, KeyError):
        return False
    return systemctl("is-active", "--quiet", "--", ex.nom) == 0 and repond(int(port)) == ex.variante


def creer(ex: Exercice) -> None:
    """Écrit (ou réécrit) l'état sain, puis démarre."""
    port = VARIANTES[ex.variante][0]
    if any(c.isspace() or c in "%\"'\\$" for c in str(ex.dossier)):
        raise Interdit("le dossier des données ne doit contenir ni espace ni %, $, guillemet")
    ex.dossier.mkdir(parents=True, exist_ok=True)
    ex.unite.parent.mkdir(parents=True, exist_ok=True)
    for f in (ex.config, ex.programme):
        if f.exists():
            f.chmod(0o600)
    # root passe outre les droits des fichiers : on retire ce pouvoir au service d'exercice
    limite = "CapabilityBoundingSet=~CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH\n" if os.geteuid() == 0 else ""
    ex.programme.write_text(PROGRAMME, encoding="utf-8")
    ex.config.write_text(json.dumps({"nom": ex.variante, "port": port}), encoding="utf-8")
    ex.unite.write_text(f"[Unit]\nDescription=Black Ops exercice {ex.variante}\n\n"
                        f"[Service]\nExecStart=/usr/bin/python3 -I {ex.programme} {ex.config}\nRestart=no\n{limite}",
                        encoding="utf-8")
    ex.reference.write_text(json.dumps(etat_fichiers(ex), ensure_ascii=False), encoding="utf-8")
    relancer(ex)


def etat_fichiers(ex: Exercice) -> dict:
    etat = {}
    for cle, f in (("unite", ex.unite), ("config", ex.config), ("programme", ex.programme)):
        mode = f.stat().st_mode & 0o777
        try:
            texte = f.read_text(encoding="utf-8") if mode & 0o444 else None
        except PermissionError:
            texte = None
        etat[cle] = {"chemin": str(f), "mode": mode, "texte": texte}
    return etat


def supprimer(ex: Exercice) -> None:
    """Arrête et retire tout ce que l'exercice a créé."""
    systemctl("stop", "--", ex.nom)
    systemctl("reset-failed", "--", ex.nom)
    ex.unite.unlink(missing_ok=True)
    Path(f"{ex.unite}.avant").unlink(missing_ok=True)
    if ex.dossier.exists():
        for f in ex.dossier.iterdir():
            f.chmod(0o600)
            f.unlink()
        ex.dossier.rmdir()
    systemctl("daemon-reload")
