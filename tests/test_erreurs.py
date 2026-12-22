import unittest

from entrainement import datasets_erreurs as d
from entrainement.erreurs import evolution, ontologie_projet, suivre


class TestErreurs(unittest.TestCase):
    def test_origine_et_point_a_corriger(self):
        r = d.executer(d.projet("stock", d.outils("cause", "stock")))
        s = r["suivi"]
        self.assertEqual((s["erreur"], s["origine"]["type"]), ("RuntimeError", "FileNotFoundError"))
        self.assertEqual(s["liens"], ["cause_directe"])
        self.assertEqual(s["a_corriger"]["fichier"], "/projet/outils.py")
        self.assertEqual(s["systeme"]["nom"], "ENOENT")

    def test_bibliotheque_hors_point_a_corriger(self):
        s = d.executer(d.projet("stock", d.outils("retour", "stock")))["suivi"]
        self.assertEqual(s["a_corriger"]["fichier"], "/projet/outils.py")
        self.assertEqual(s["systeme"]["code"], 2)

    def test_evolution(self):
        pas = d.parcours_travail("stock")
        effets = [evolution(a, b)["effet"] for a, b in zip(pas, pas[1:])]
        self.assertEqual(effets, ["nouvelle_erreur"] * 3 + ["resolu", "reste_reussi", "regression"])

    def test_ontologie(self):
        g = ontologie_projet(d.projet("stock", d.outils("commande", "stock")))
        self.assertIn(["service.traiter_stock", "appelle", "outils.lire_stock"], g["aretes"])
        self.assertIn(["outils.lire_stock", "execute", "commande:outil_stock"], g["aretes"])

    def test_sans_erreur(self):
        self.assertEqual(suivre(""), {"erreur": None})


if __name__ == "__main__":
    unittest.main()
