"""Essai d'un code candidat DANS le bac (stdin : JSON ; stdout : JSON après la marque).

Autonome : lancé avec -I ; il ne charge que la bibliothèque standard et executer.py, son voisin.
"""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import resource
import struct
import sys
import zlib

MARQUE = "@@RESULTAT@@"


def _voisin():
    spec = importlib.util.spec_from_file_location("bo_executer", pathlib.Path(__file__).with_name("executer.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _png(chemin):
    """Une image 8 x 8 blanche, écrite sans PIL."""
    def bloc(genre, corps):
        return struct.pack(">I", len(corps)) + genre + corps + struct.pack(">I", zlib.crc32(genre + corps))

    p = pathlib.Path(chemin)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0))
                  + bloc(b"IDAT", zlib.compress((b"\x00" + b"\xff" * 24) * 8)) + bloc(b"IEND", b""))


def _ecart(chemin, voulu):
    if voulu == "absent":
        return os.path.lexists(chemin)
    if voulu == "pdf":
        return not (os.path.isfile(chemin) and pathlib.Path(chemin).read_bytes().startswith(b"%PDF"))
    return not os.path.exists(chemin)


def main():
    essai = json.load(sys.stdin)
    os.umask(0o022)
    for limite, valeur in ((resource.RLIMIT_AS, 500 << 20), (resource.RLIMIT_FSIZE, 32 << 20),
                           (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(limite, (valeur, valeur))
    os.chdir("/travail")
    os.mkdir("d")
    os.chdir("d")
    r = {"reussi": False, "erreur": "", "module_absent": "", "ecarts": []}
    try:
        for genre, chemin in essai["preparation"]:
            if genre == "image":
                _png(chemin)
        _voisin().preparer([e for e in essai["preparation"] if e[0] != "image"])
    except BaseException as e:
        r.update(preparation_ratee=f"{type(e).__name__}: {e}")
    else:
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                exec(compile(essai["code"], "<candidat>", "exec"), {"__name__": "__main__"})
        except ModuleNotFoundError as e:
            r.update(module_absent=e.name or "?", erreur=str(e))
        except BaseException as e:  # l'issue est justement ce que l'on observe
            r.update(erreur=f"{type(e).__name__}: {e}")
        else:
            r["ecarts"] = [[c, v] for c, v in essai["attendus"] if _ecart(c, v)]
            r["reussi"] = not r["ecarts"]
    sys.stdout.flush()
    print("\n" + MARQUE + json.dumps(r))


if __name__ == "__main__":
    main()
