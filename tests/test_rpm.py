"""Avec un FAUX rpm : vérifie la lecture et les fiches, pas la compatibilité avec le vrai rpm."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from entrainement import datasets_rpm as r

FAUX = r'''#!/usr/bin/env python3
import sys
S, F, f = "\x1f", "\x1e", sys.argv[-1]
def ecrire(*l): sys.stdout.write("".join(S.join(x) + F for x in l))
if sys.argv[1] == "-Va":
    print("S.5....T.  c /etc/demo.conf"); print("missing     /usr/share/demo"); sys.exit(1)
if "SUMMARY" in f:
    ecrire(["demo", "demo-1-1.x86_64", "Démo", "1", "(none)", "echo ok\nfin", "(none)", "(none)"],
           ["base", "base-1-1.x86_64", "Base", "1", "(none)", "(none)", "(none)", "(none)"])
elif "FILENAMES" in f:
    ecrire(["demo-1-1.x86_64", "/usr/bin/demo", str(0o104755), "root", "root", "", ""],
           ["demo-1-1.x86_64", "/etc/demo.conf", str(0o100644), "root", "root", "c", ""])
elif "REQUIRENAME" in f:
    ecrire(["demo-1-1.x86_64", "libbase"], ["demo-1-1.x86_64", "rpmlib(X)"])
else:
    ecrire(["base-1-1.x86_64", "libbase"])
'''


class TestRpm(unittest.TestCase):
    def test_index_fiches_et_securite(self):
        with tempfile.TemporaryDirectory() as tmp:
            faux = Path(tmp, "rpm")
            faux.write_text(FAUX, encoding="utf-8")
            faux.chmod(0o755)
            with mock.patch.dict(os.environ, {"PATH": f"{tmp}:{os.environ['PATH']}"}):
                db = r.indexer(Path(tmp, "i.sqlite3"))
                lots = r.generer(db, verifier_fichiers=True)
        tous = [x for l in lots.values() for x in l]
        demo = next(x for x in tous if x.get("tache") == "decrire_paquet" and x["paquet"].startswith("demo"))
        self.assertEqual((demo["depend_de"], demo["non_resolus"], demo["scripts"]),
                         (["base-1-1.x86_64"], ["rpmlib(X)"], ["POSTIN"]))
        self.assertTrue(any(x.get("risques") == ["setuid"] for x in tous))
        absent = next(x for x in tous if x.get("tache") == "lire_verification" and x["chemin"] == "/usr/share/demo")
        self.assertEqual(absent["changements"], ["absent"])


if __name__ == "__main__":
    unittest.main()
