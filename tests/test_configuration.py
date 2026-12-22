import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import base, configuration


class Configuration(unittest.TestCase):
    def test_reglages_secrets_et_changements(self):
        d = Path(tempfile.mkdtemp())
        etc = d / "etc"
        (etc / "NetworkManager/system-connections").mkdir(parents=True)
        (etc / "app.conf").write_text("# c\n[main]\nport = 80\npassword = hunter2\n")
        (etc / "shadow").write_text("root:HACHE")
        (etc / "NetworkManager/system-connections/wifi").write_text("psk=motdepasse")
        (etc / "lien").symlink_to("app.conf")
        with mock.patch.dict(os.environ, {"BLACKOPS_DONNEES": str(d / "donnees")}):
            db = base.ouvrir()
            premier = configuration.relever(db, str(etc))
            (etc / "app.conf").write_text("[main]\nport = 8080\npassword = autre\n")
            (etc / "app.conf").chmod(0o666)
            second = configuration.relever(db, str(etc))
            texte = configuration.resume(db, second)
            wifi = etc / "NetworkManager/system-connections/wifi"
            wifi.write_text("psk=nouveaupasse")
            troisieme = configuration.relever(db, str(etc))
            self.assertIn(f"modifié : {wifi}", configuration.changements(db, troisieme))
        self.assertEqual(configuration.changements(db, premier), [])
        for attendu in ("- [main] port 80", "+ [main] port 8080", "modifiable par tous"):
            self.assertIn(attendu, texte)
        tout = "\n".join(db.iterdump())
        lus = set(db.execute(
            "SELECT r.cle, r.valeur FROM reglage r JOIN fichier_config f USING (empreinte) "
            "WHERE f.statut='secret'"))
        self.assertIn(("root", "défini"), lus)
        self.assertIn(("psk", "<SECRET>"), lus)
        for secret in ("hunter2", "HACHE", "motdepasse", "nouveaupasse"):
            self.assertNotIn(secret, tout)


if __name__ == "__main__":
    unittest.main()
