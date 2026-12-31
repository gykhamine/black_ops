import json
import unittest

from api.canaux import repondre
from moteur.admin_lecture import commande_lecture


class AdminLecture(unittest.TestCase):
    def test_commandes(self):
        for phrase, attendu in (
            ("liste les services en échec", "systemctl --failed"),
            ("Voir les ports ouverts ?", "ss -tulnp"),
            ("quel service consomme le plus de mémoire ?", "ps "),
            ("pourquoi nginx ne démarre pas ?", "systemctl status --no-pager -- nginx;"),
        ):
            self.assertTrue(commande_lecture(phrase).startswith(attendu), phrase)

    def test_rien_au_moindre_doute(self):
        for phrase in ("supprime les services en échec", "écris une fonction qui liste les ports ouverts",
                       "état de nginx; rm -rf /", "pourquoi $(reboot) ne démarre pas", "journal de -f"):
            self.assertIsNone(commande_lecture(phrase), phrase)

    def test_appel_outil(self):
        r = repondre({"tools": [{"function": {"name": "bash"}}],
                      "messages": [{"role": "user", "content": "voir l'espace disque"}]}, "serena")
        self.assertEqual(json.loads(r["tool_calls"][0]["function"]["arguments"]), {"command": "df -h"})


if __name__ == "__main__":
    unittest.main()
