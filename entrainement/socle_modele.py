"""Préentraînement du socle commun (cahier 25.5 et 29.1) : un petit décodeur en JAX, sur CPU.

    python3 -m entrainement.socle_commun                 # d'abord le vocabulaire
    python3 -m entrainement.socle_modele --pas 2000

Écrit donnees/modeles/socle.gy (environ 2,4 millions de paramètres, float32). Il n'est pas servi :
c'est le point de départ commun des experts générateurs, qui restent à écrire.
"""
from __future__ import annotations

import argparse
import json
import zlib
from functools import partial
from pathlib import Path

import jax
import jax.numpy as jnp
import numpy as np
import optax

from collecte import base
from modeles.format_gy import ecrire_gy
from moteur import vocabulaire

from .socle_commun import documents

DIMENSION, COUCHES, TETES, INTERNE = 192, 4, 4, 640
CONTEXTE_MAX = 768


def initialiser(graine: int) -> dict:
    tirage = np.random.default_rng(graine)

    def matrice(*forme):
        return jnp.asarray(tirage.normal(0.0, 0.02, forme), dtype=jnp.float32)

    p = {"plongement": matrice(vocabulaire.TAILLE, DIMENSION), "norme": jnp.ones(DIMENSION, jnp.float32)}
    for i in range(COUCHES):
        p[f"c{i}.qkv"] = matrice(DIMENSION, 3 * DIMENSION)
        p[f"c{i}.sortie"] = matrice(DIMENSION, DIMENSION)
        p[f"c{i}.monte"] = matrice(DIMENSION, INTERNE)
        p[f"c{i}.descend"] = matrice(INTERNE, DIMENSION)
        p[f"c{i}.norme1"] = jnp.ones(DIMENSION, jnp.float32)
        p[f"c{i}.norme2"] = jnp.ones(DIMENSION, jnp.float32)
    return p


def _norme(x, echelle):
    return x / jnp.sqrt(jnp.mean(x * x, axis=-1, keepdims=True) + 1e-6) * echelle


def _tourner(x):
    """Positions rotatives ; x : (lot, positions, têtes, largeur)."""
    positions, largeur = x.shape[1], x.shape[3]
    frequences = 1.0 / (10000.0 ** (jnp.arange(0, largeur, 2) / largeur))
    angles = jnp.arange(positions)[:, None] * frequences[None, :]
    cos, sin = jnp.cos(angles)[None, :, None, :], jnp.sin(angles)[None, :, None, :]
    pair, impair = x[..., 0::2], x[..., 1::2]
    return jnp.concatenate([pair * cos - impair * sin, pair * sin + impair * cos], axis=-1)


def passer(p: dict, jetons):
    """jetons (lot, positions) -> scores (lot, positions, vocabulaire)."""
    lot, positions = jetons.shape
    largeur = DIMENSION // TETES
    h = p["plongement"][jetons]
    masque = jnp.tril(jnp.ones((positions, positions), dtype=bool))
    for i in range(COUCHES):
        qkv = (_norme(h, p[f"c{i}.norme1"]) @ p[f"c{i}.qkv"]).reshape(lot, positions, 3, TETES, largeur)
        q, k, v = _tourner(qkv[:, :, 0]), _tourner(qkv[:, :, 1]), qkv[:, :, 2]
        notes = jnp.einsum("bqtd,bktd->btqk", q, k) / np.sqrt(largeur)
        notes = jnp.where(masque, notes, -1e30)
        vu = jnp.einsum("btqk,bktd->bqtd", jax.nn.softmax(notes, axis=-1), v)
        h = h + vu.reshape(lot, positions, DIMENSION) @ p[f"c{i}.sortie"]
        cache = jax.nn.gelu(_norme(h, p[f"c{i}.norme2"]) @ p[f"c{i}.monte"])
        h = h + cache @ p[f"c{i}.descend"]
    return _norme(h, p["norme"]) @ p["plongement"].T


def perte(p: dict, fenetre):
    scores = passer(p, fenetre[:, :-1])
    cibles = fenetre[:, 1:]
    erreurs = optax.softmax_cross_entropy_with_integer_labels(scores, cibles)
    poids = (cibles != vocabulaire.PAD).astype(jnp.float32)
    return jnp.sum(erreurs * poids) / jnp.maximum(jnp.sum(poids), 1.0)


@partial(jax.jit, static_argnames="optimiseur")
def _pas(p, etat, fenetre, optimiseur):
    valeur, gradient = jax.value_and_grad(perte)(p, fenetre)
    maj, etat = optimiseur.update(gradient, etat, p)
    return optax.apply_updates(p, maj), etat, valeur


def flux() -> tuple[np.ndarray, np.ndarray]:
    """(entraînement, réservé) : des documents entiers sont mis à part, toujours les mêmes."""
    appris, reserves = [], []
    for texte in documents():
        cible = reserves if zlib.crc32(texte.encode()) % 10 == 0 else appris
        cible.extend([vocabulaire.DEBUT, *vocabulaire.encoder(texte), vocabulaire.FIN])
    return np.array(appris, dtype=np.int32), np.array(reserves, dtype=np.int32)


def _lot(suite: np.ndarray, tirage, lot: int, contexte: int) -> np.ndarray:
    departs = tirage.integers(0, len(suite) - contexte - 1, lot)
    return np.stack([suite[d:d + contexte + 1] for d in departs])


def entrainer(pas: int = 2000, lot: int = 16, contexte: int = 256, graine: int = 0,
              sortie: Path | None = None) -> dict:
    if not 8 <= contexte <= CONTEXTE_MAX:
        raise ValueError(f"contexte attendu entre 8 et {CONTEXTE_MAX}")
    appris, reserves = flux()
    if min(len(appris), len(reserves)) <= contexte + 1:
        raise ValueError("socle trop petit pour ce contexte")
    p = initialiser(graine)
    optimiseur = optax.chain(optax.clip_by_global_norm(1.0), optax.adamw(
        optax.warmup_cosine_decay_schedule(0.0, 3e-3, max(pas // 20, 1), pas + 1, 3e-4), weight_decay=0.01))
    etat = optimiseur.init(p)
    tirage = np.random.default_rng(graine)
    essais = [_lot(reserves, np.random.default_rng(1), lot, contexte) for _ in range(8)]
    mesurer = jax.jit(perte)

    def mesure(poids):
        return float(np.mean([mesurer(poids, f) for f in essais]))

    avant = mesure(p)
    for n in range(1, pas + 1):
        p, etat, valeur = _pas(p, etat, _lot(appris, tirage, lot, contexte), optimiseur)
        if n % 100 == 0 or n == pas:
            print(f"pas {n}/{pas}  perte {float(valeur):.3f}  réservée {mesure(p):.3f}", flush=True)
    apres = mesure(p)
    if not np.isfinite(apres):
        raise ValueError("perte non finie : modèle non écrit")

    if sortie is None:
        dossier = base.dossier_donnees() / "modeles"
        dossier.mkdir(exist_ok=True)
        sortie = dossier / "socle.gy"
    catalogue = Path(__file__).resolve().parents[1] / "catalogue" / "env_hash.txt"
    ecrire_gy(sortie, {
        "convention": "gy-socle-1", "competence": "socle",
        "env_hash": catalogue.read_text(encoding="utf-8").strip(),
        "architecture": {"dimension": DIMENSION, "couches": COUCHES, "tetes": TETES,
                         "interne": INTERNE, "contexte": contexte},
        "vocabulaire": vocabulaire.empreinte(), "graine": graine,
        "bibliotheques": {"jax": jax.__version__, "optax": optax.__version__, "numpy": np.__version__},
        "eval": {"perte_avant": avant, "perte_reservee": apres, "pas": pas},
    }, {nom: np.asarray(a, dtype=np.float32) for nom, a in p.items()})
    return {"modele": str(sortie), "perte_avant": avant, "perte_reservee": apres,
            "parametres": int(sum(a.size for a in p.values())), "octets": Path(sortie).stat().st_size}


if __name__ == "__main__":
    options = argparse.ArgumentParser(description="Préentraînement du socle commun")
    for nom, defaut in (("pas", 2000), ("lot", 16), ("contexte", 256), ("graine", 0)):
        options.add_argument(f"--{nom}", type=int, default=defaut)
    print(json.dumps(entrainer(**vars(options.parse_args())), ensure_ascii=False, indent=1))
