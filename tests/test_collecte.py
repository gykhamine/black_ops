"""python3 -m unittest -v tests.test_collecte"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["BLACKOPS_DONNEES"] = tempfile.mkdtemp(prefix="bo-tests-")

from collecte import bac_a_sable, base, etiqueter, scenarios, statique
from moteur.masquage import masquer_secrets


class Introspection(unittest.TestCase):
    def test_deux_lancements_memes_lignes(self):
        db = base.ouvrir()
        lire = lambda: [db.execute(f"SELECT * FROM {t} ORDER BY 1,2").fetchall()
                        for t in ("action", "parametre", "appel")]
        statique.remplir(db, "shutil")
        premier = lire()
        statique.remplir(db, "shutil")
        self.assertTrue(all(premier))
        self.assertEqual(premier, lire())


class Bac(unittest.TestCase):
    """Les quatre points de l'étape 2."""

    def sonde(self, code, delai=30):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "sonde.py").write_text(code, encoding="utf-8")
            r = bac_a_sable.lancer("", delai, Path(d), "sonde.py")
        self.assertEqual(r[0], 0, r[2])
        return r[1].strip()

    def test_pas_d_ecriture_hors_du_bac(self):
        with tempfile.NamedTemporaryFile(delete=False, dir=Path.home()) as temoin:
            temoin.write(b"intact")
        try:
            sortie = self.sonde(
                "import os\n"
                f"for c in ({temoin.name!r}, '/usr/essai', '/code/essai', '/essai'):\n"
                "    try:\n        open(c, 'w').write('x'); print('ECRIT', c)\n"
                "    except OSError:\n        pass\n"
                "open('/travail/ok', 'w').write('x'); print('fin')\n")
            self.assertEqual(sortie, "fin")
            self.assertEqual(Path(temoin.name).read_bytes(), b"intact")
        finally:
            os.unlink(temoin.name)

    def test_pas_de_reseau(self):
        self.assertEqual(self.sonde(
            "import socket\n"
            "try:\n    socket.create_connection(('1.1.1.1', 53), 3); print('JOINT')\n"
            "except OSError:\n    print('coupe')\n"), "coupe")

    def test_dossier_personnel_invisible(self):
        self.assertEqual(self.sonde(
            f"import os\nprint(os.path.exists({str(Path.home())!r}), os.path.exists('/home'), "
            "os.path.exists('/etc/passwd'))\n"), "False False False")

    def test_essai_trop_long_tue(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.sonde("import time\ntime.sleep(60)\n", delai=3)


class Essais(unittest.TestCase):
    def test_deux_passages_memes_issues(self):
        essais = [e for e in scenarios.pour_module("shutil") if e["nom"] == "copy"]
        passage = lambda: [etiqueter.issue(bac_a_sable.essayer(e)) for e in essais]
        premier = passage()
        self.assertEqual(premier, passage())
        self.assertNotIn("autre", premier)

    def test_secrets_masques(self):
        self.assertNotIn("hunter2", masquer_secrets("password=hunter2"))
        self.assertNotIn("hunter2", masquer_secrets("https://moi:hunter2@exemple.org/x"))


class Demande(unittest.TestCase):
    def test_francais_vers_code_executable(self):
        from entrainement import modele_demande
        from moteur.chaine import Refus, traiter
        with self.assertRaises(Refus):  # sans modèle activé : comme avant
            traiter("copie 'a.txt' vers 'b.txt'")
        self.assertFalse(modele_demande.construire(activer=True)["active"])  # trop d'erreurs
        # Activation forcée, pour tester le câblage seulement.
        with mock.patch.object(modele_demande, "EXACTITUDE_MIN", 0.0):
            self.assertTrue(modele_demande.construire(activer=True)["active"])
        code = traiter("peux-tu copier 'a.txt' en 'b.txt'")
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.txt").write_text("a")
            subprocess.run(["python3", "-I", "-c", code], cwd=d, check=True)
            self.assertEqual(Path(d, "b.txt").read_text(), "a")
        with self.assertRaises(Refus):
            traiter("supprime le dossier 'x'", "agent.creer_pdf")


if __name__ == "__main__":
    unittest.main()
