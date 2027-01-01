import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from moteur import composition, systeme


def choix(texte):
    t = systeme.extraire(texte)[0].lower()
    for mot, action in (("crée l'archive", "shutil.make_archive"), ("copie", "shutil.copy"), ("supprime", "shutil.rmtree"), ("liste", "os.listdir"),
                        ("déplace", "shutil.move"), ("crée", "os.mkdir")):
        if action and mot in t:
            return "py:" + action, 0.99
    return "hors_liste", 1.0


@mock.patch.object(systeme, "choisir_action", choix)
class Composition(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "projet").mkdir()
        (self.d / "projet" / "f").write_text("x")

    def refus(self, demande, motif, etape):
        with self.assertRaises(systeme.Refus) as c:
            composition.planifier(demande)
        self.assertEqual((str(c.exception), c.exception.etape), (motif, etape))

    def test_reference_resolue_et_code_executable(self):
        code = systeme.traiter_naturel("crée l'archive 'p.zip' de 'projet' et copie-la vers 'copie.zip'")
        subprocess.run([sys.executable, "-c", code], cwd=self.d, check=True)
        self.assertTrue((self.d / "copie.zip").is_file())

    def test_elision_n_est_pas_un_guillemet(self):
        self.assertEqual(systeme.extraire("crée l'archive 'p.zip' de l'été 'l'an'")[1], ["p.zip", "l'an"])

    def test_apostrophes_francaises(self):
        self.assertEqual(systeme.extraire("copie l'archive 'p.zip' dans l'autre dossier 'n'")[1], ["p.zip", "n"])

    def test_dedans(self):
        plan = composition.planifier("crée 'n' puis copie 'a' dedans")
        self.assertEqual(plan[1]["arguments"], {"src": "a", "dst": "n"})

    def test_ambigu_refuse(self):
        self.refus("copie 'a' vers 'b' puis supprime-le", "reference_ambigue", 2)

    def test_apres_deplacement(self):
        self.refus("déplace 'a' vers 'b' puis copie 'a' vers 'c'", "echec_prevu_source_absente", 2)

    def test_apres_suppression(self):
        self.refus("supprime 'd' puis liste 'd/x'", "echec_prevu_source_absente", 2)

    def test_conflit_de_type(self):
        self.refus("copie 'a' vers 'b' puis liste 'a'", "echec_prevu_type_source", 2)

    def test_deja_cree(self):
        self.refus("crée 'n' puis crée 'n'", "echec_prevu_destination_existe", 2)

    def test_disque_reel(self):
        self.refus(f"liste '{self.d}/absent'", "echec_prevu_source_absente", 1)

    def test_negation_et_condition(self):
        for d in ("ne supprime pas 'a'", "n'efface pas 'a'", "si 'a' existe supprime 'a'"):
            self.refus(d, "demande_conditionnelle_ou_negative", 1)

    def test_consequences_et_raisonnement(self):
        plan = composition.planifier("crée 'n' puis supprime 'n'")
        self.assertEqual(plan[0]["consequences"]["cree"], ["n"])
        self.assertEqual(plan[1]["remarques"][0]["code"], "travail_annule")
        self.assertEqual(plan[0]["discipline"], "systeme")


class Essais(unittest.TestCase):
    def test_prediction_conforme_a_l_execution(self):
        from entrainement import essais_compositions as e
        self.assertEqual([r for r in (e.essayer(g) for g in range(60)) if r["ecarts"]], [])


if __name__ == "__main__":
    unittest.main()
