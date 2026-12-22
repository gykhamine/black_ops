import gzip
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import base, var
from entrainement import journaux


class Var(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        env = mock.patch.dict(os.environ, {"BLACKOPS_DONNEES": str(self.d / "donnees")})
        env.start()
        self.addCleanup(env.stop)
        self.db = base.ouvrir()

    def test_journaux_lus_caches_inventories(self):
        racine = self.d / "var"
        for n in range(60):
            (racine / "cache" / f"c{n}").mkdir(parents=True)
            (racine / "cache" / f"c{n}" / "objet").write_text("contenu-prive " * n)
        (racine / "log").mkdir()
        (racine / "log" / "app.log").write_text("open failed token=abc123secret\n" * 3)
        with gzip.open(racine / "log" / "app.log.1.gz", "wt") as f:
            f.write("".join(f"service m{chr(97 + i % 26)}{chr(97 + i // 26)} prêt\n" for i in range(60)))
        releve = var.relever(self.db, str(racine))
        tout = str(self.db.execute("SELECT * FROM evenement_var").fetchall())
        self.assertNotIn("abc123secret", tout)
        self.assertIn("contenu-prive", tout)  # tout fichier texte de /var est lu
        self.assertEqual(self.db.execute("SELECT nombre FROM evenement_var WHERE gabarit LIKE 'open%'").fetchone(), (3,))
        self.assertIn("62 fichiers", var.resume(self.db, releve))
        textes = journaux.apprendre(self.db)
        self.assertIn("NON entraînée", textes[0])  # pas d'étiquettes journald ici
        self.assertTrue(any(t.startswith("var : ") and "inhabituel" in t for t in textes))

    def test_gravite_apprise_sur_les_etiquettes(self):
        releve = base.inserer(self.db, "releve_var", {"racine": "/var", "releve_le": "x"})
        for i in range(300):
            mot, p = (("disque illisible", 3), ("cadence réduite", 4), ("tâche terminée", 6))[i % 3]
            base.inserer(self.db, "evenement_var", {"releve_id": releve, "source": f"s{i % 12}",
                                                    "gabarit": f"{mot} {chr(97 + i % 26)}{chr(97 + i // 26)}",
                                                    "priorite": p, "nombre": 1})
        self.assertIn("activé", journaux.gravite(self.db))


if __name__ == "__main__":
    unittest.main()
