"""Avec de faux systemctl et journalctl qui lancent vraiment le programme d'exercice."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import base, services as releves
from entrainement import actions, causes, reparer
from exercices import episode, fautes, services
from moteur import superviseur

SYSTEMCTL = r'''#!/usr/bin/env python3
import os, re, signal, subprocess, sys, time
from pathlib import Path
d = Path(os.environ["FAUX"]); a = [x for x in sys.argv[1:] if x not in ("--user", "--", "--quiet")]
unites = Path(os.environ["BLACKOPS_UNITES"])
def vivant(n):
    try:
        pid = int((d / (n + ".pid")).read_text())
        return Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z"
    except (OSError, ValueError):
        return False
def arreter(n):
    if vivant(n): os.kill(int((d / (n + ".pid")).read_text()), signal.SIGKILL); time.sleep(0.05)
    (d / (n + ".pid")).unlink(missing_ok=True)
if a[0] == "restart":
    n = a[1]; arreter(n)
    cmd = re.search(r"ExecStart=(.*)", (unites / n).read_text()).group(1).split()
    conf = Path(cmd[-1])
    with open(d / (n + ".log"), "w") as log:
        if conf.stat().st_mode & 0o444 == 0:      # les tests peuvent tourner en root
            log.write(f"PermissionError: [Errno 13] Permission denied: '{conf}'\n")
        else:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
            (d / (n + ".pid")).write_text(str(p.pid))
elif a[0] == "stop":
    arreter(a[1]); (d / (a[1] + ".log")).unlink(missing_ok=True)
elif a[0] == "is-active":
    sys.exit(0 if vivant(a[1]) else 3)
elif a[0] in ("list-units", "list-unit-files"):
    for f in unites.glob("*.service"): print(f.name, "loaded")
elif a[0] == "show":
    for n in a[3:]:
        if vivant(n): print(f"Id={n}\nLoadState=loaded\nActiveState=active\nSubState=running\n")
        else: print(f"Id={n}\nLoadState=loaded\nActiveState=failed\nSubState=failed\nResult=exit-code\nExecMainStatus=1\n")
'''
JOURNALCTL = r'''#!/usr/bin/env python3
import os, sys
from pathlib import Path
f = Path(os.environ["FAUX"]) / (sys.argv[sys.argv.index("-u") + 1] + ".log")
print(f.read_text() if f.exists() else "")
'''


class Exercices(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        for nom, texte in (("systemctl", SYSTEMCTL), ("journalctl", JOURNALCTL)):
            (d / nom).write_text(texte)
            (d / nom).chmod(0o755)
        self.d = d
        env = mock.patch.dict(os.environ, {
            "PATH": f"{d}:{os.environ['PATH']}", "FAUX": str(d), "BLACKOPS_UNITES": str(d / "unites"),
            "BLACKOPS_DONNEES": str(d / "donnees"), "BLACKOPS_ATTENTE": "0.4",
            "BLACKOPS_EXERCICES": str(d / "donnees" / "exercices")})
        env.start()
        self.addCleanup(env.stop)
        root = mock.patch.object(services, "preparer_root")
        root.start()
        self.addCleanup(root.stop)
        self.db = base.ouvrir()

    def test_chaque_faute_reparee_sans_trace(self):
        for faute in fautes.FAUTES:
            with self.subTest(faute):
                self.assertTrue(episode.derouler(self.db, "alpha", faute))
        self.assertEqual(list((self.d / "unites").glob("*")), [])
        self.assertEqual(list((self.d / "donnees" / "exercices").glob("*")), [])
        for (s,) in self.db.execute("SELECT symptomes FROM episode"):
            self.assertNotIn("faute", json.loads(s))

    def test_hors_exercice_refuse(self):
        for nom in ("sshd.service", "bo-exercice-../x.service", "bo-exercice-zulu.service"):
            with self.assertRaises(services.Interdit):
                services.de_nom(nom)

    def test_entrainement_automatique(self):
        textes = reparer.un_tour(cible=1)
        self.assertEqual(len(textes), 2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM episode WHERE repare=1").fetchone()[0], 40)
        self.assertEqual(reparer.un_tour(cible=1), [])  # rien de nouveau

    def test_modeles_et_proposition(self):
        for variante in ("alpha", "bravo", "charlie", "delta"):
            for faute in fautes.FAUTES:
                self.assertTrue(episode.derouler(self.db, variante, faute))
        rapport = causes.mesurer_et_construire(causes.lire(self.db), "faute", "foret", causes.regles,
                                               "causes", False)
        self.assertEqual(rapport["essais"], 20)
        # Activation forcée pour tester le branchement, quel que soit le résultat de la comparaison.
        eps = causes.lire(self.db)
        for cible, modele, fichier, lot in (
                ("faute", "foret", "causes", eps),
                ("reparation", "arbre", "actions", [actions._avec_cause(e, e["faute"]) for e in eps])):
            with mock.patch.object(causes.juger, "bat_la_reference", return_value=True):
                causes.mesurer_et_construire(lot, cible, modele, causes.regles, fichier, True)
        episode.preparer(self.db, "echo", "chemin")  # service jamais vu
        self.addCleanup(services.supprimer, services.Exercice("echo"))
        superviseur.proposer(self.db, releves.relever(self.db, True))
        n, pourquoi = self.db.execute("SELECT id, cause FROM proposition").fetchone()
        self.assertEqual(pourquoi, "chemin")
        self.assertFalse(services.sain(services.Exercice("echo")))
        superviseur.decider(self.db, n, "acceptee")
        self.assertEqual(superviseur.executer(self.db, n), 0)
        import time
        time.sleep(0.5)
        self.assertTrue(services.sain(services.Exercice("echo")))


if __name__ == "__main__":
    unittest.main()
