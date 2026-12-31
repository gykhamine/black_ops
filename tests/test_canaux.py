"""Formes attendues par Serena et l'agent : python3 -m unittest -v tests.test_canaux"""
import json
import unittest
from unittest import mock

from api import canaux
from moteur.chaine import Refus

OUTILS = [{"type": "function", "function": {"name": "bash"}}]
CODE = "import shutil\nprint(shutil.which('ls'))\n"


def corps(prompt, systeme="Tu codes.", **k):
    return {"messages": [{"role": "system", "content": systeme}, {"role": "user", "content": prompt}], **k}


class Canaux(unittest.TestCase):
    def test_modules_et_commandes(self):
        m = canaux.repondre(corps("Abstract Base Classes", "… au format :\nPy:nom_du_module"), "serena")
        self.assertIn("Py:abc", m["content"].splitlines())
        c = canaux.repondre(corps("espace disque libre", "… au format :\nCmd:nom_commande"), "serena")
        self.assertIn("Cmd:df", c["content"].splitlines())

    def test_agent_appelle_puis_termine(self):
        with mock.patch.object(canaux, "traiter", return_value=CODE):
            m = canaux.repondre(corps("où est ls ?", tools=OUTILS), "serena")
        self.assertEqual(json.loads(m["tool_calls"][0]["function"]["arguments"])["command"][:10], "python3 -c")
        suite = corps("où est ls ?", tools=OUTILS)
        suite["messages"] += [m, {"role": "tool", "tool_call_id": "t", "content": "/usr/bin/ls"}]
        fin = canaux.repondre(suite, "serena")
        self.assertNotIn("tool_calls", fin)
        self.assertEqual(fin["content"], "/usr/bin/ls")

    def test_terminal(self):
        p = 'DEMANDE : "où est ls ?"\nOBJECTIF : Réponds UNIQUEMENT par la commande shell exacte.\n'
        with mock.patch.object(canaux, "traiter", return_value=CODE) as t:
            m = canaux.repondre(corps(p), "serena")
        self.assertEqual(t.call_args[0][0], "où est ls ?")
        self.assertTrue(m["content"].startswith("```bash\npython3 -c "))

    def test_scripts_de_l_agent_refuses(self):
        for entree in canaux.ENTREES:
            with self.assertRaises(Refus) as r:
                canaux.repondre(corps(f"définit `{entree}`"), "agentgy")
            self.assertEqual(str(r.exception), "modele_indisponible")

    def test_demande_libre_sans_modele(self):
        with self.assertRaises(Refus):
            canaux.repondre(corps("explique ce bloc"), "serena")

    def test_creer_pdf_inchange(self):
        m = canaux.repondre(corps("creer_pdf(titre='T', images=['a.png'], sortie='r.pdf')"), "serena")
        self.assertTrue(m["content"].startswith("```python\n"))


if __name__ == "__main__":
    unittest.main()
