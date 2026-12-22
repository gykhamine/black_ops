"""Échanges avec un ESP32 : python3 -m entrainement.datasets_esp32

Côté hôte (PC) : code réellement exécuté contre une puce SIMULÉE (pseudo-terminal, sockets locales).
Côté puce (MicroPython) : extraits écrits à la main, seule la syntaxe est vérifiée.
"""
from __future__ import annotations

import ast
import hashlib
import json
import platform
from pathlib import Path

from . import datasets_erreurs as d
from .erreurs import lire_traceback, ontologie_projet, suivre

SORTIE = Path(__file__).resolve().parents[1] / "socle" / "esp32"
MESURES = ("temperature", "humidite", "relais", "distance", "lumiere", "pression")
MESURE_EVAL = "pression"

SERIE = '''import os
import pty
import select
import threading
import tty


def brancher(reponse):
    """ESP32 simulé : None = muet, b'' = débranché après la commande."""
    maitre, esclave = pty.openpty()
    tty.setraw(esclave)
    nom = os.ttyname(esclave)

    def puce():
        os.read(maitre, 100)
        if reponse == b'':
            os.close(maitre)
        elif reponse is not None:
            os.write(maitre, reponse)

    threading.Thread(target=puce, daemon=True).start()
    return nom, esclave


def demander(port, commande, delai=0.5):
    fd = os.open(port, os.O_RDWR | os.O_NOCTTY)
    tty.setraw(fd)
    os.write(fd, commande)
    recu = b''
    while not recu.endswith(b'\\n'):
        if not select.select([fd], [], [], delai)[0]:
            raise TimeoutError('ESP32 muet sur la liaison série')
        morceau = os.read(fd, 1024)
        if not morceau:
            raise ConnectionError('ESP32 débranché')
        recu += morceau
    return recu.decode('utf-8')
'''

# cas : (réponse de la puce, port forcé, exception attendue, couche en faute, piste)
CAS_SERIE = {
    "succes": (b"OK 21\n", None, None, None, "aucune"),
    "muet": (None, None, "TimeoutError", "puce", "vérifier que le programme de la puce tourne et répond"),
    "port_absent": (b"OK 1\n", "/dev/ttyUSB99", "FileNotFoundError", "hote", "vérifier le nom du port et le câble"),
    "pas_un_port": (b"OK 1\n", "main.py", "termios.error", "hote", "ouvrir un port série, pas un fichier"),
    "octets_illisibles": (b"\xff\xfe\x00\n", None, "UnicodeDecodeError", "liaison", "vérifier le débit des deux côtés"),
    "reponse_inattendue": (b"ERR capteur\n", None, "ValueError", "puce", "lire le message renvoyé par la puce"),
    "exception_puce": (b"Traceback (most recent call last):\n", None, "RuntimeError", "puce",
                       "corriger le programme MicroPython"),
}
UTILISATION = '''import serie


def lire_{m}():
    port, garde = serie.brancher({reponse!r})
    texte = serie.demander({port}, b'LIRE {m}\\n')
    if texte.startswith('Traceback'):
        raise RuntimeError('exception sur la puce : ' + texte.strip())
    etat, valeur = texte.split()
    return int(valeur)
'''
RESEAU = {
    "refus": ("s = socket.socket()\ns.bind(('127.0.0.1', 0))\nport = s.getsockname()[1]\ns.close()\n"
              "socket.create_connection(('127.0.0.1', port), timeout=0.3)",
              "ConnectionRefusedError", "puce", "le serveur de la puce n'écoute pas : adresse, port, programme"),
    "tcp_muet": ("s = socket.create_server(('127.0.0.1', 0))\nc = socket.create_connection(s.getsockname(), timeout=0.2)\n"
                 "return c.recv(100)", "TimeoutError", "puce", "connexion ouverte mais aucune réponse"),
    "tcp_coupe": ("s = socket.create_server(('127.0.0.1', 0))\nc = socket.create_connection(s.getsockname())\n"
                  "s.accept()[0].close()\ndonnees = c.recv(100)\nif not donnees:\n"
                  "    raise ConnectionError('la puce a fermé la connexion')",
                  "ConnectionError", "puce", "redémarrage ou fermeture côté puce"),
    "udp_muet": ("s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\ns.bind(('127.0.0.1', 0))\ns.settimeout(0.2)\n"
                 "return s.recvfrom(100)", "TimeoutError", "liaison", "UDP ne garantit rien : réessayer, vérifier le Wi-Fi"),
}
PUCE = {
    "gpio": "from machine import Pin\n\nled = Pin(2, Pin.OUT)\nled.value(1)\n",
    "adc": "from machine import ADC, Pin\n\nadc = ADC(Pin(34))\nadc.atten(ADC.ATTN_11DB)\nprint(adc.read())\n",
    "i2c": "from machine import I2C, Pin\n\ni2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=400000)\nprint(i2c.scan())\n",
    "uart": "from machine import UART\n\nuart = UART(2, baudrate=115200, tx=17, rx=16)\nuart.write('OK\\n')\n",
    "wifi": "import network\n\nwlan = network.WLAN(network.STA_IF)\nwlan.active(True)\nwlan.connect(SSID, MOT_DE_PASSE)\n"
            "while not wlan.isconnected():\n    pass\nprint(wlan.ifconfig())\n",
    "serveur": "import socket\n\ns = socket.socket()\ns.bind(('0.0.0.0', 8000))\ns.listen(1)\nclient, adresse = s.accept()\n"
               "client.send(b'OK\\n')\nclient.close()\n",
}


def generer() -> dict[str, list]:
    lots: dict[str, list] = {}
    env = f"python{platform.python_version()}-puce-simulee"

    def ajouter(famille, m, **champs):
        ex = hashlib.sha256(json.dumps([famille, m, champs], sort_keys=True).encode()).hexdigest()[:12]
        chemin = f"eval/{famille}" if m == MESURE_EVAL else famille
        lots.setdefault(chemin, []).append({"ex": ex, "famille": famille, "source": f"esp32:{m}", "env": env,
                                            **champs})

    def essai(famille, m, code, attendue, couche, piste):
        r = d.executer(code)
        if r["suivi"]["erreur"] != attendue:
            raise RuntimeError(f"{m} : {attendue} attendue\n{r['stderr']}")
        ajouter(famille, m, tache="diagnostiquer", origine="execution", verifie=True,
                entree={"code": r["code"], "stderr": r["stderr"]},
                sortie={**r["suivi"], "couche": couche, "piste": piste})
        ajouter("ontologie", m, tache="decrire_projet", origine="execution", verifie=True,
                entree={"code": r["code"]}, sortie=ontologie_projet(r["code"]))

    for m in MESURES:
        for reponse, port, attendue, couche, piste in CAS_SERIE.values():
            outils = UTILISATION.format(m=m, reponse=reponse, port=repr(port) if port else "port")
            essai("serie", m, {**d.projet(m, outils), "serie.py": SERIE}, attendue, couche, piste)
        for corps, attendue, couche, piste in RESEAU.values():
            texte = "\n".join("    " + l for l in corps.splitlines())
            essai("reseau", m, d.projet(m, f"import socket\n\n\ndef lire_{m}():\n{texte}\n"), attendue, couche, piste)
    for nom, code in PUCE.items():
        ast.parse(code)
        ajouter("micropython", nom, tache="ecrire_puce", origine="ecrit", verifie=False,
                entree={"demande": nom}, sortie={"code": code})
    return lots


def verifier() -> tuple[int, int]:
    total = erreurs = 0
    for f in sorted(SORTIE.rglob("*.jsonl")):
        for ligne in f.read_text(encoding="utf-8").splitlines():
            x = json.loads(ligne)
            if x["tache"] == "diagnostiquer":
                calcule = suivre(x["entree"]["stderr"])
                ok = all(x["sortie"][k] == v for k, v in calcule.items())
            elif x["tache"] == "decrire_projet":
                ok = ontologie_projet(x["entree"]["code"]) == x["sortie"]
            else:
                ok = bool(ast.parse(x["sortie"]["code"]))
            total += 1
            erreurs += not ok
    return total, erreurs


def main() -> None:
    for nom, lignes in sorted(generer().items()):
        chemin = SORTIE / f"{nom}.jsonl"
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes), encoding="utf-8")
        print(f"{nom} : {len(lignes)}")
    print("vérification (total, erreurs) :", verifier())


if __name__ == "__main__":
    main()
