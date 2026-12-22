"""Gabarits Python, un par réparation. Les arguments sont lus sur place, pas appris.

Chaque code est autonome (`python3 -I -c`), ne touche qu'un service d'exercice et garde une copie
`.avant` de ce qu'il modifie, pour pouvoir revenir en arrière.
"""
from __future__ import annotations

import json

from moteur.verificateur import verifier_syntaxe
from securite.audit_code import auditer_blanc

from .services import Exercice

MODULES = {"subprocess", "pathlib", "socket", "json"}


def _relance(ex: Exercice) -> str:
    return "".join(f"    subprocess.run(['systemctl', '--user', {', '.join(map(repr, a))}], check={c})\n"
                   for a, c in ((["daemon-reload"], True), (["reset-failed", "--", ex.nom], False),
                                (["restart", "--", ex.nom], True)))


def _remettre(chemin: str, texte: str, mode: int) -> str:
    return (f"    f = pathlib.Path({chemin!r})\n"
            f"    f.chmod(0o600)\n"
            f"    pathlib.Path({chemin + '.avant'!r}).write_bytes(f.read_bytes())\n"
            f"    f.write_text({texte!r}, encoding='utf-8')\n"
            f"    f.chmod({mode})\n")


def corriger_chemin(ex, ref):
    u = ref["unite"]
    return _remettre(u["chemin"], u["texte"], u["mode"])


def restaurer_configuration(ex, ref):
    c = ref["config"]
    return _remettre(c["chemin"], c["texte"], c["mode"])


def retablir_droits(ex, ref):
    return "".join(f"    pathlib.Path({f['chemin']!r}).chmod({f['mode']})\n" for f in ref.values())


def changer_port(ex, ref):
    c = ref["config"]
    return ("    with socket.socket() as s:\n"
            "        s.bind(('127.0.0.1', 0))\n"
            "        port = s.getsockname()[1]\n"
            f"    f = pathlib.Path({c['chemin']!r})\n"
            f"    pathlib.Path({c['chemin'] + '.avant'!r}).write_bytes(f.read_bytes())\n"
            "    conf = json.loads(f.read_text(encoding='utf-8'))\n"
            "    conf['port'] = port\n"
            "    f.write_text(json.dumps(conf), encoding='utf-8')\n")


def ne_rien_faire(ex, ref):
    return None


REPARATIONS = {
    "corriger_chemin": corriger_chemin,
    "retablir_droits": retablir_droits,
    "changer_port": changer_port,
    "restaurer_configuration": restaurer_configuration,
    "rien": ne_rien_faire,
}
# La réparation connue de chaque faute injectée (sert d'étiquette).
ATTENDUE = {"chemin": "corriger_chemin", "droits": "retablir_droits", "port": "changer_port",
            "configuration": "restaurer_configuration", "aucune": "rien"}


def code(nom: str, ex: Exercice) -> str:
    ref = json.loads(ex.reference.read_text(encoding="utf-8"))
    corps = REPARATIONS[nom](ex, ref)
    if corps is None:
        return "print('rien à faire')\n"
    source = ("import json\nimport pathlib\nimport socket\nimport subprocess\n\n\ndef agir():\n"
              + corps + _relance(ex) + "\n\nagir()\n")
    if verifier_syntaxe(source) or auditer_blanc(source, MODULES):
        raise ValueError(f"code rejeté : {nom}")
    return source
