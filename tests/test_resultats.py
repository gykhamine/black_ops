"""Enregistrement des résultats, masquage, validation et datasets."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import catalogue_geant as cat
from entrainement import datasets_catalogue, usage
from moteur.masquage import masquer_secrets
from moteur.resultats import issue, noter
from moteur.verif_catalogue import commande_absente


def appel(i, commande):
    return {"id": i, "function": {"name": "bash", "arguments": json.dumps({"command": commande})}}


class Resultats(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.dict(os.environ, {"BLACKOPS_DONNEES": d.name})
        p.start()
        self.addCleanup(p.stop)

    def _noter(self):
        noter([{"role": "user", "content": "deux appels"},
               {"role": "assistant", "tool_calls": [appel("bo1", "python3 -c 'print(1)'"), appel("bo2", "df -h")]},
               {"role": "tool", "tool_call_id": "bo2", "content": "code de retour 1"},
               {"role": "tool", "tool_call_id": "bo1", "content": "1\ncode de retour 0"}], "serena", str)

    def test_appariement(self):
        self._noter()
        self.assertEqual({r["appel_id"]: r["issue"] for r in usage.lignes()}, {"bo1": "reussi", "bo2": "echec"})

    def test_issue(self):
        self.assertEqual(issue("-- No entries -- 0 error"), "inconnu")
        self.assertEqual(issue('{"returncode": 0, "stdout": ""}'), "reussi")
        self.assertEqual(issue("Traceback (most recent call last)\n  ..."), "echec")

    def test_secrets(self):
        for texte in ('DB_PASSWORD=zz9secret', 'SECRET_KEY = "zz9secret"', '{"password": "zz9secret"}',
                      "--password zz9secret", "AWS_SECRET_ACCESS_KEY=zz9secret", "Authorization: Bearer zz9secret",
                      "password='zz9 secret'", "https://moi:zz9secret@exemple.org"):
            self.assertNotIn("zz9", masquer_secrets(texte), texte)
        self.assertNotIn("ghp_", masquer_secrets("clé ghp_" + "a1" * 18))
        self.assertEqual(masquer_secrets("PWD=/home/moi"), "PWD=/home/moi")

    def test_seul_le_valide_entre_au_dataset(self):
        self._noter()
        self.assertEqual(datasets_catalogue.exemples(), [])
        premier = next(r for r in usage.en_attente() if r["appel_id"] == "bo1")
        usage.valider([premier["id"]], True)
        x, = datasets_catalogue.exemples()
        self.assertEqual((x["langage"], x["code"]), ("python", "print(1)"))

    def test_chaque_programme_est_verifie(self):
        for nom in ("ps", "head"):
            d = cat.racine() / "commandes" / cat._nom_dossier(nom)
            d.mkdir(parents=True)
            (d / "commande.json").write_text("{}")
        self.assertIsNone(commande_absente("ps -e | head -n 3"))
        self.assertEqual(commande_absente("ps -e; inconnu -x"), "inconnu")


if __name__ == "__main__":
    unittest.main()
