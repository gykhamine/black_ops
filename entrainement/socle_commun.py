"""Socle commun : les textes d'entraînement partagés et le vocabulaire qui en découle.

    python3 -m entrainement.socle_commun

Les dossiers eval/ ne sont jamais lus : ils servent à mesurer.
"""
from __future__ import annotations

import json
from pathlib import Path

from moteur import vocabulaire

SOCLE = Path(__file__).resolve().parents[1] / "socle"
# Champs de suivi : ils n'apprennent rien au modèle.
IGNORES = {"ex", "env", "origine", "verifie", "famille"}


def _chaines(valeur) -> list[str]:
    if isinstance(valeur, str):
        return [valeur]
    if isinstance(valeur, dict):
        return [t for cle, v in valeur.items() if cle not in IGNORES for t in _chaines(v)]
    if isinstance(valeur, list):
        return [t for v in valeur for t in _chaines(v)]
    return []


def documents(racine: Path = SOCLE):
    """Un document par ligne de jeu, dans un ordre fixe, sans doublon."""
    vus = set()
    for fichier in sorted(racine.rglob("*.jsonl")):
        if "eval" in fichier.relative_to(racine).parts:
            continue
        with fichier.open(encoding="utf-8") as f:
            for brut in f:
                if not brut.strip():
                    continue
                texte = "\n".join(t for t in _chaines(json.loads(brut)) if t.strip())
                if texte and texte not in vus:
                    vus.add(texte)
                    yield texte


def construire(sortie: Path = vocabulaire.FICHIER, taille: int = vocabulaire.TAILLE) -> dict:
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers

    textes = list(documents())
    if not textes:
        raise ValueError(f"aucun texte dans {SOCLE}")
    outil = Tokenizer(models.BPE(unk_token="<unk>"))
    outil.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    outil.decoder = decoders.ByteLevel()
    # L'alphabet d'octets complet garantit qu'aucune écriture ne tombe sur <unk>.
    outil.train_from_iterator(textes, trainers.BpeTrainer(
        vocab_size=taille, special_tokens=list(vocabulaire.SPECIAUX),
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(), show_progress=False))
    partiel = sortie.with_suffix(".partiel")
    outil.save(str(partiel))
    partiel.replace(sortie)
    return {"documents": len(textes), "jetons": outil.get_vocab_size(), "empreinte": vocabulaire.empreinte(sortie)}


if __name__ == "__main__":
    print(json.dumps(construire(), ensure_ascii=False, indent=1))
