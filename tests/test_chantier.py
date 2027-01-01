"""Vocabulaire, routeur, plan et vérification par exécution. Aucun modèle requis.

    python3 -m unittest -v tests.test_chantier
"""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import bac_a_sable
from moteur import systeme
from moteur.routeur import charger_cles, classer
from orchestrateur import chef
from orchestrateur.chantier import decouper
from orchestrateur.experts import EXPERTS, Candidat
from orchestrateur.verification import preparer_essai, verifier


def choix(texte):
    nu = systeme.extraire(texte)[0].lower()
    for mot, action in (("copie", "shutil.copy"), ("crée", "os.mkdir"), ("supprime", "os.remove")):
        if mot in nu:
            return "py:" + action, 0.99
    return "hors_liste", 1.0


def bac_disponible():
    try:
        bac_a_sable.isolation()
    except bac_a_sable.BacIndisponible:
        return False
    return True


class Plan(unittest.TestCase):
    def test_une_tache_par_action(self):
        racine = decouper("crée le dossier 'a' puis copie 'f et g' dans 'a'")
        self.assertEqual([t.plan["demande"] for t in racine.enfants],
                         ["crée le dossier 'a'", "copie 'f et g' dans 'a'"])

    def test_un_appel_structure_reste_entier(self):
        appel = "creer_pdf('a puis b', ['x.png'], 's.pdf')"
        self.assertEqual([t.plan["demande"] for t in decouper(appel).enfants], [appel])


class Routeur(unittest.TestCase):
    def test_chaque_expert_gagne_sur_sa_forme(self):
        fiches = charger_cles(chef.FICHES)
        self.assertEqual(set(fiches), set(EXPERTS))
        self.assertEqual(classer("copie 'x.txt' vers 'y.txt'", fiches)[0][0], "actions")
        self.assertEqual(classer("creer_pdf(titre='T', images=['i.png'], sortie='o.pdf')", fiches)[0][0],
                         "creer_pdf")


@mock.patch.object(systeme, "choisir_action", choix)
class Chef(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.dict(os.environ, {"BLACKOPS_DONNEES": d.name})
        p.start()
        self.addCleanup(p.stop)

    def test_un_bloc_en_echec_ne_rend_aucun_code(self):
        r = chef.resoudre("crée le dossier 'a' puis chante une chanson")
        self.assertEqual((r.ok, r.code), (False, ""))

    def test_un_echec_a_l_essai_n_est_jamais_rendu(self):
        with mock.patch.object(chef, "verifier", return_value=("echec", "essai")):
            r = chef.resoudre("crée le dossier 'a'")
        self.assertEqual((r.ok, r.code), (False, ""))

    def test_sans_bac_la_preuve_exigee_refuse(self):
        with mock.patch.object(chef, "verifier", return_value=("non_verifiable", "bac_indisponible")):
            self.assertTrue(chef.resoudre("crée le dossier 'a'").ok)
            self.assertFalse(chef.resoudre("crée le dossier 'a'", exiger_preuve=True).ok)


class Essai(unittest.TestCase):
    def test_chemin_absolu_rejoue_dans_le_bac(self):
        candidat = Candidat("actions", "import os\nos.mkdir('/home/x/a')\n", chemins=["/home/x/a"],
                            attendus=[["/home/x/a", "present"]])
        essai = preparer_essai(candidat)
        self.assertNotIn("'/home/x/a'", essai["code"])
        self.assertEqual(essai["attendus"], [["_racine/home/x/a", "present"]])

    def test_preparation_d_une_suite(self):
        with mock.patch.object(systeme, "choisir_action", choix):
            c = EXPERTS["actions"].proposer(["crée le dossier 'a'", "copie 'f.txt' dans le dossier 'a'"], "serena")
        self.assertIn(["fichier", "f.txt"], c.preparation)
        self.assertNotIn(["dossier", "a"], c.preparation)  # créé par la première étape

    @unittest.skipUnless(bac_disponible(), "ni bwrap ni unshare")
    def test_execution_reelle_dans_le_bac(self):
        bon = Candidat("actions", "import os\nos.mkdir('a')\n", attendus=[["a", "present"]])
        faux = Candidat("actions", "import os\nos.mkdir('b')\n", attendus=[["a", "present"]])
        casse = Candidat("actions", "import os\nos.remove('absent')\n")
        self.assertEqual(verifier(bon), ("verifie", ""))
        self.assertEqual(verifier(faux)[0], "echec")
        self.assertEqual(verifier(casse)[0], "echec")


@unittest.skipUnless(importlib.util.find_spec("tokenizers"), "tokenizers absent")
class Vocabulaire(unittest.TestCase):
    def test_aller_retour(self):
        from entrainement.socle_commun import construire
        from moteur import vocabulaire

        with tempfile.TemporaryDirectory() as d:
            sortie = Path(d) / "v.json"
            r = construire(sortie, taille=600)
            self.assertLessEqual(r["jetons"], 600)
            texte = "copie 'été.txt' → 数据"
            self.assertEqual(vocabulaire.decoder(vocabulaire.encoder(texte, sortie), sortie), texte)


if __name__ == "__main__":
    unittest.main()
