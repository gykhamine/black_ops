import unittest

import numpy as np

from entrainement import modele_langage
from moteur.chaine import Refus, lire_arguments
from moteur.langage import vecteur


class Langage(unittest.TestCase):
    def test_toutes_les_ecritures(self):
        for texte in ("crée le dossier", "أنشئ المجلد", "创建文件夹"):
            self.assertTrue(np.any(vecteur(texte)), texte)

    def test_dataset_valide(self):
        self.assertEqual({x["langue"] for x in modele_langage.lire()}, {"fr", "en", "es", "ar", "zh"})

    def test_mot_seul_va_au_modele(self):
        with self.assertRaisesRegex(Refus, "modele_indisponible"):
            lire_arguments("列出文件")


if __name__ == "__main__":
    unittest.main()
