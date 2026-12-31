"""Les trois branchements : prévision, demandes refusées, actions et étapes."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from entrainement import apprendre_demandes, modele_demande
from moteur import prevision, systeme


class Boucle(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)
        p = mock.patch.dict(os.environ, {"BLACKOPS_DONNEES": d.name})
        p.start()
        self.addCleanup(p.stop)

    def _choix(self, demande):
        action = "py:os.mkdir" if "crée" in demande else "py:os.listdir" if "liste" in demande else "py:shutil.copy"
        return action, 0.99

    def test_etapes_et_ordre(self):
        self.assertEqual(systeme.etapes("crée 'a puis b' puis liste 'c'"), ["crée 'a puis b'", "liste 'c'"])
        with mock.patch.object(systeme, "choisir_action", self._choix):
            code = systeme.traiter_naturel("crée le dossier 'n', puis vers 'n/b' copie 'a'")
        self.assertEqual(code, "import os\nos.mkdir('n')\nimport shutil\nshutil.copy('a', 'n/b')\n")

    def test_une_etape_refusee_refuse_tout(self):
        with mock.patch.object(systeme, "choisir_action", lambda d: ("hors_liste", 1.0) if "danse" in d else self._choix(d)):
            with self.assertRaises(systeme.Refus):
                systeme.traiter_naturel("liste 'a' puis danse")

    def test_actions_decouvertes(self):
        (self.d / "src").mkdir()
        (self.d / "src" / "f").write_text("x")
        for action, valeurs in (("py:pathlib.Path.mkdir", ["neuf"]), ("py:shutil.make_archive", ["src", "sortie.zip"])):
            code = systeme.ecrire_code(action, valeurs)
            subprocess.run([sys.executable, "-c", code], cwd=self.d, check=True)
        self.assertTrue((self.d / "neuf").is_dir())
        self.assertTrue((self.d / "sortie.zip").is_file())

    def test_sans_modele_pas_de_prevision(self):
        self.assertIsNone(prevision.echec_prevu("py:shutil.copy", {"src": "/absent", "dst": "/x"}))

    def test_prevision_consultee(self):
        import numpy as np
        import pandas as pd
        from entrainement import encoder, modeles_systeme
        dossier = self.d / "modeles"
        dossier.mkdir()
        cadre = pd.DataFrame([{"module": "shutil", "nom": "copy", "effets": "lit,ecrit", "args_json": "{}",
                               "nb_requis_manquants": 0, "nb_args_inconnus": 0, "uid": 0, "selinux": None,
                               "source_existe": e, "source_type": "fichier" if e else "absent",
                               "dest_existe": 0, "parent_ecrivable": 1} for e in (0, 1) * 20])
        codage = encoder.table_codage(cadre)
        X, noms = encoder.encoder(cadre, codage)
        chemin = dossier / "issue_actif.gy"
        modeles_systeme.entrainer("arbre", X, np.array([0, 1] * 20), chemin)
        Path(f"{chemin}.codage.json").write_text(json.dumps(
            {"codage": codage, "classes": ["ressource_absente", "succes"], "colonnes": noms}))
        (self.d / "la").write_text("x")
        absent = {"src": str(self.d / "absent"), "dst": str(self.d / "b")}
        self.assertEqual(prevision.echec_prevu("py:shutil.copy", absent), "ressource_absente")
        self.assertIsNone(prevision.echec_prevu("py:shutil.copy", dict(absent, src=str(self.d / "la"))))
        self.assertIsNone(prevision.echec_prevu("py:shutil.copy", {"src": "absent", "dst": "b"}))

    def test_refus_puis_exemple_puis_entrainement(self):
        phrases = [f"renomme {m} 'a' 'b'" for m in ("", "le fichier", "ceci", "vite", "donc")]
        (self.d / "non_servies.jsonl").write_text("".join(json.dumps(
            {"canal": "terminal", "motif": "demande_non_reconnue", "demande": p}) + "\n" for p in phrases))
        jeux = [apprendre_demandes.etiqueter(i, "py:os.rename") for i in list(apprendre_demandes.a_etiqueter())]
        self.assertEqual((jeux.count("train"), jeux.count("test")), (4, 1))
        self.assertEqual(apprendre_demandes.a_etiqueter(), {})
        train, _ = modele_demande.jeux(modele_demande.exemples())
        self.assertNotIn("py:os.rename", train)  # un seul test : pas encore admise
        r = modele_demande.construire(activer=True)
        self.assertEqual(r["active"], r["activable"])
        self.assertEqual((self.d / "modeles" / "demande_actif.gy").exists(), r["active"])


if __name__ == "__main__":
    unittest.main()
