"""Avec de faux systemctl et journalctl : le format de votre machine reste à vérifier."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import base, services
from moteur import superviseur

SYSTEMCTL = r'''#!/usr/bin/env python3
import os, sys
from pathlib import Path
d = Path(os.environ["FAUX"]); a = sys.argv[1:]
if "list-units" in a or "list-unit-files" in a:
    for n in ("web", "lent", "base", "cups", "vieux", "sshd"): print(n + ".service loaded")
    print("modele@.service static")
elif "show" in a:
    for n in a[a.index("--") + 1:]:
        n = n.removesuffix(".service")
        actif, sous, plus = {
            "web": ("active", "running", "NRestarts=2\nActiveEnterTimestampMonotonic=" + (d / "depuis").read_text()),
            "lent": ("failed", "failed", "Result=timeout"),
            "base": ("failed", "failed", "Result=exit-code"),
            "cups": ("inactive", "dead", "TriggeredBy=cups.socket"),
            "vieux": ("inactive", "dead", ""),
            "sshd": ("failed", "failed", "Result=timeout")}[n]
        if n == "lent" and (d / "relance").exists(): actif, sous = "active", "running"
        print(f"Id={n}.service\nLoadState=loaded\nActiveState={actif}\nSubState={sous}\n{plus}\n")
elif "status" in a:
    sys.exit(3)
elif "restart" in a:
    (d / "relance").write_text("oui")
'''
JOURNALCTL = r'''#!/usr/bin/env python3
import sys
nom = sys.argv[sys.argv.index("-u") + 1] if "-u" in sys.argv else ""
print({"base.service": "open /etc/x: Permission denied token=abc123secret",
       "lent.service": "start operation timed out", "sshd.service": "timed out"}.get(nom, ""))
'''


class Services(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        for nom, texte in (("systemctl", SYSTEMCTL), ("journalctl", JOURNALCTL)):
            (d / nom).write_text(texte)
            (d / nom).chmod(0o755)
        (d / "depuis").write_text("100")
        self.dossier = d
        env = mock.patch.dict(os.environ, {"PATH": f"{d}:{os.environ['PATH']}", "FAUX": str(d),
                                           "BLACKOPS_DONNEES": str(d / "donnees")})
        env.start()
        self.addCleanup(env.stop)
        self.db = base.ouvrir()

    def etats(self, releve):
        return dict(self.db.execute("SELECT nom, etat FROM service WHERE releve_id=?", (releve,)))

    def test_etats_et_redemarrages(self):
        e = self.etats(services.relever(self.db))
        self.assertEqual([e[n + ".service"] for n in ("web", "lent", "cups", "vieux")],
                         ["en_cours", "en_echec", "dormant", "arrete"])
        self.assertNotIn("modele@.service", e)
        (self.dossier / "depuis").write_text("900")  # relancé à la main entre deux relevés
        r = services.relever(self.db)
        self.assertIn("redémarré", services.resume(self.db, r))

    def test_proposer_sans_agir(self):
        superviseur.proposer(self.db, services.relever(self.db))
        p = dict(self.db.execute("SELECT service, genre FROM proposition"))
        self.assertEqual(p, {"base.service": "diagnostic", "lent.service": "action",
                             "sshd.service": "diagnostic"})
        self.assertFalse((self.dossier / "relance").exists())
        journal = str(self.db.execute("SELECT message FROM service_journal").fetchall())
        self.assertNotIn("abc123secret", journal)

    def test_execution_apres_accord_seulement(self):
        superviseur.proposer(self.db, services.relever(self.db))
        n = self.db.execute("SELECT id FROM proposition WHERE service='lent.service'").fetchone()[0]
        with self.assertRaises(superviseur.Refus):
            superviseur.executer(self.db, n)
        superviseur.decider(self.db, n, "acceptee")
        self.assertEqual(superviseur.executer(self.db, n), 0)
        self.assertEqual(self.db.execute("SELECT etat_apres FROM proposition WHERE id=?", (n,)).fetchone()[0],
                         "en_cours")
        with self.assertRaises(superviseur.Refus):
            superviseur.executer(self.db, n)

    def test_diagnostic_complet_malgre_status(self):
        superviseur.proposer(self.db, services.relever(self.db))
        n = self.db.execute("SELECT id FROM proposition WHERE service='base.service'").fetchone()[0]
        superviseur.decider(self.db, n, "acceptee")
        self.assertEqual(superviseur.executer(self.db, n), 0)
        self.assertIn("Permission denied",
                      self.db.execute("SELECT sortie FROM proposition WHERE id=?", (n,)).fetchone()[0])

    def test_nom_piege_refuse(self):
        for nom in ("-x.service", "a b.service", "x';import os;'.service"):
            with self.assertRaises(superviseur.Refus):
                superviseur.rediger(nom, "systeme", "", True)


if __name__ == "__main__":
    unittest.main()
