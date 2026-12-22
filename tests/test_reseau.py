"""Avec de faux outils : les formats de votre machine restent à vérifier."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from collecte import base, reseau

FAUX = {
    "ip": '''import json,sys,os
if "neigh" in sys.argv: print(json.dumps([{"dst":"10.0.0.1","dev":"eth0","lladdr":open(os.environ["MAC"]).read()}]))
elif "route" in sys.argv: print('[{"dst":"default","gateway":"10.0.0.1","dev":"eth0"}]')
else: print('[{"ifname":"eth0","operstate":"UP","address":"aa:bb","addr_info":[{"local":"10.0.0.2","prefixlen":24}]}]')''',
    "nft": 'import sys; print("Operation not permitted", file=sys.stderr); sys.exit(1)',
    "iptables-save": 'print("# date\\n*filter\\n:INPUT ACCEPT [5:300]\\n-A INPUT -j DROP\\nCOMMIT")',
    "mmcli": '''import sys
if "-L" in sys.argv: print("/org/freedesktop/ModemManager1/Modem/0 [x] y")
else: print("modem.generic.state : connected\\nmodem.3gpp.imei : 356938035643809")''',
}


class Reseau(unittest.TestCase):
    def test_releve_refus_et_changements(self):
        d = Path(tempfile.mkdtemp())
        for nom, code in FAUX.items():
            (d / nom).write_text(f"#!{sys.executable}\n{code}\n")
            (d / nom).chmod(0o755)
        (d / "mac").write_text("11:11")
        with mock.patch.dict(os.environ, {"PATH": str(d), "MAC": str(d / "mac"),
                                          "BLACKOPS_DONNEES": str(d / "donnees")}):
            db = base.ouvrir()
            premier = reseau.relever(db)
            self.assertEqual(reseau.changements(db, premier), [])
            (d / "mac").write_text("66:66")
            second = reseau.relever(db)
            diff = reseau.changements(db, second)
        statuts = dict(db.execute("SELECT sonde, statut FROM sonde_reseau WHERE releve_id=?", (second,)))
        self.assertEqual([statuts[s] for s in ("arp", "nftables", "usb", "modems")],
                         ["ok", "refus", "absent", "ok"])
        self.assertEqual([x for x in diff if x[0] == "arp"],
                         [("arp", "ajoute", "10.0.0.1 eth0", "66:66"), ("arp", "disparu", "10.0.0.1 eth0", "11:11")])
        tout = str(db.execute("SELECT * FROM element_reseau").fetchall())
        self.assertNotIn("356938035643809", tout)
        self.assertIn("filter -A INPUT -j DROP", tout)


if __name__ == "__main__":
    unittest.main()
