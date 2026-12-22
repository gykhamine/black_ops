import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import base, configuration
from entrainement import zones


class Zones(unittest.TestCase):
    def test_apprend_l_habituel_et_signale_l_ecart(self):
        d = Path(tempfile.mkdtemp())
        etc = d / "etc"
        etc.mkdir()
        for i in range(80):
            (etc / f"s{i}.conf").write_text(f"cle = {i}\n")
            (etc / f"s{i}.conf").chmod(0o644)
        (etc / "intrus.conf").write_text("x = 1\n" * 2000)
        (etc / "intrus.conf").chmod(0o4777)
        with mock.patch.dict(os.environ, {"BLACKOPS_DONNEES": str(d / "donnees")}):
            db = base.ouvrir()
            self.assertFalse(zones.entrainer_zone(db, "reseau")["entrainee"])  # pas de données
            configuration.relever(db, str(etc))
            r = zones.entrainer_zone(db, "configuration")
        self.assertIn(str(etc / "intrus.conf"), r["inhabituels"])


if __name__ == "__main__":
    unittest.main()
