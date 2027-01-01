"""Essai depuis le terminal.

    python3 -m perception micro 5             # enregistre 5 s et transcrit
    python3 -m perception son fichier.ogg
    python3 -m perception camera
    python3 -m perception image fichier.png
    python3 -m perception dire "texte" sortie.wav
"""
import json
import sys
from pathlib import Path

from . import Indisponible, image, son


def main(a: list[str]) -> None:
    match a:
        case ["micro", secondes]:
            print(son.transcrire(son.enregistrer(float(secondes))))
        case ["son", chemin]:
            print(son.transcrire(Path(chemin).read_bytes()))
        case ["camera"]:
            print(json.dumps(image.analyser(image.capturer()), ensure_ascii=False, indent=1))
        case ["image", chemin]:
            print(json.dumps(image.analyser(Path(chemin).read_bytes()), ensure_ascii=False, indent=1))
        case ["dire", texte, sortie]:
            Path(sortie).write_bytes(son.synthetiser(texte))
        case _:
            sys.exit(__doc__)


try:
    main(sys.argv[1:])
except (Indisponible, OSError, ValueError) as e:
    sys.exit(f"Black Ops : {e}")
