import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import base, noyau
from entrainement import zones


class Noyau(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        env = mock.patch.dict(os.environ, {"BLACKOPS_DONNEES": str(self.d / "donnees")})
        env.start()
        self.addCleanup(env.stop)
        self.db = base.ouvrir()

    def test_tout_est_lu_sauf_tubes_et_peripheriques(self):
        proc, run = self.d / "proc", self.d / "run"
        (proc / "12").mkdir(parents=True)
        run.mkdir()
        for f, t in (("meminfo", "MemTotal: 5"), ("kmsg", "x"), ("12/environ", "SECRET=1"), ("12/comm", "bash")):
            (proc / f).write_text(t)
        (run / "jeton").write_text("abc")
        os.mkfifo(proc / "tube")  # l'ouvrir en lecture bloquerait
        for i in range(60):
            (run / f"f{i}").write_text("")
        r = noyau.relever(self.db, {str(proc): "/proc", str(run): "/run"})
        lus = dict(self.db.execute("SELECT chemin, valeur FROM entree_noyau WHERE valeur <> ''"))
        self.assertEqual(lus["/run/jeton"], "abc")
        self.assertEqual(lus["/proc/kmsg"], "x")
        self.assertIn("/proc/12/environ", lus)
        self.assertNotIn("/proc/tube", lus)
        self.assertIn("1 tube", noyau.resume(self.db, r))
        self.assertTrue(zones.entrainer_zone(self.db, "noyau")["entrainee"])

    def test_peripherique_jamais_ouvert(self):
        self.assertIsNone(noyau._valeur("/dev/null"))
        self.assertEqual([l[7] for l in noyau.parcourir("/dev", "/dev") if l[1] in ("caractere", "bloc") and l[7]], [])


if __name__ == "__main__":
    unittest.main()
