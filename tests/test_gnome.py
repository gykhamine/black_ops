"""Avec Gio seul : GTK, Adwaita et GNOME Shell sont à vérifier sur la machine."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import base, gnome
from entrainement import gnome as apprentissage
from moteur import gnome as pilote


class Gnome(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        env = mock.patch.dict(os.environ, {"BLACKOPS_DONNEES": str(d / "donnees"), "HOME": str(d),
                                           "GSETTINGS_BACKEND": "memory"})
        env.start()
        self.addCleanup(env.stop)
        self.db = base.ouvrir()

    def test_introspection_exercice_et_recherche(self):
        if not list(gnome.reglages()):
            self.skipTest("aucun schéma GSettings")
        self.db.executemany("INSERT OR REPLACE INTO element_gnome VALUES (?,?,?,?,?,?)",
                            [*gnome.reglages(), *gnome.api((("Gio", "2.0"),))])
        self.assertIn("reglage", gnome.resume(self.db))
        self.assertIn("methode", gnome.resume(self.db))
        self.assertIn("acceptées", apprentissage.pratiquer(self.db))
        self.assertIn("5 premiers", apprentissage.mesurer(self.db, 50))
        self.assertTrue(apprentissage.chercher(self.db, "settings"))

    def test_extension_sans_ecraser(self):
        dossier = pilote.creer_extension("essai@gykhamine", "Essai")
        self.assertTrue((dossier / "extension.js").exists())
        with self.assertRaises(FileExistsError):
            pilote.creer_extension("essai@gykhamine", "Essai")
        with self.assertRaises(ValueError):
            pilote.creer_extension("../x@y/z", "Essai")


if __name__ == "__main__":
    unittest.main()
