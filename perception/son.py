"""Son -> texte et texte -> son, par les serveurs locaux déjà utilisés par Serena.

Bibliothèques importées à l'usage : PyDub (et ffmpeg), PyAudio, requests.
"""
from __future__ import annotations

import io
import os
import wave

from . import Indisponible

OCTETS_MAX = 25 * 1024 * 1024
DUREE_MAX = 120  # secondes
FREQUENCE = 16000
MOTEURS = ("whisper", "crispasr")


def _url(moteur: str) -> str:
    port = {"whisper": 8081, "crispasr": 8082}[moteur]
    return os.environ.get(f"BLACKOPS_{moteur.upper()}_URL", f"http://127.0.0.1:{port}").rstrip("/")


def format_audio(octets: bytes) -> str:
    """Reconnu à l'en-tête : une liste de lecture déguisée ne doit pas arriver jusqu'à ffmpeg."""
    if octets[:4] == b"RIFF" and octets[8:12] == b"WAVE":
        return "wav"
    for debut, nom in ((b"OggS", "ogg"), (b"fLaC", "flac"), (b"ID3", "mp3"), (b"\xff\xfb", "mp3"),
                       (b"\xff\xf3", "mp3"), (b"\x1a\x45\xdf\xa3", "webm")):
        if octets.startswith(debut):
            return nom
    if octets[4:8] == b"ftyp":
        return "mp4"
    raise Indisponible("format_audio_inconnu")


def normaliser(octets: bytes) -> bytes:
    """Tout fichier audio -> WAV 16 kHz mono 16 bits."""
    if not octets or len(octets) > OCTETS_MAX:
        raise Indisponible("taille_audio_invalide")
    nom = format_audio(octets)
    from pydub import AudioSegment
    try:
        son = AudioSegment.from_file(io.BytesIO(octets), format=nom, duration=DUREE_MAX + 1)
    except Exception as e:  # pydub lève plusieurs types selon ffmpeg
        raise Indisponible("audio_illisible") from e
    if len(son) > DUREE_MAX * 1000:
        raise Indisponible("audio_trop_long")
    sortie = io.BytesIO()
    son.set_frame_rate(FREQUENCE).set_channels(1).set_sample_width(2).export(sortie, format="wav")
    return sortie.getvalue()


def enregistrer(secondes: float) -> bytes:
    """Micro de cette machine -> WAV."""
    if not 0 < secondes <= DUREE_MAX:
        raise Indisponible("duree_invalide")
    import pyaudio
    audio = pyaudio.PyAudio()
    try:
        flux = audio.open(format=pyaudio.paInt16, channels=1, rate=FREQUENCE, input=True, frames_per_buffer=1024)
        try:
            donnees = b"".join(flux.read(1024, exception_on_overflow=False)
                               for _ in range(int(FREQUENCE * secondes / 1024) + 1))
        finally:
            flux.close()
    except OSError as e:
        raise Indisponible("micro_indisponible") from e
    finally:
        audio.terminate()
    sortie = io.BytesIO()
    with wave.open(sortie, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(FREQUENCE)
        f.writeframes(donnees)
    return sortie.getvalue()


def _poster(url: str, **arguments):
    import requests
    try:
        reponse = requests.post(url, timeout=180, **arguments)
        reponse.raise_for_status()
    except requests.RequestException as e:
        raise Indisponible("moteur_vocal_injoignable") from e
    return reponse


def transcrire(octets: bytes, langue: str = "auto", moteur: str | None = None) -> str:
    moteur = moteur or os.environ.get("BLACKOPS_STT", "whisper")
    if moteur not in MOTEURS:
        raise Indisponible("moteur_inconnu")
    chemin = "/inference" if moteur == "whisper" else "/v1/audio/transcriptions"
    reponse = _poster(_url(moteur) + chemin, files={"file": ("entree.wav", normaliser(octets), "audio/wav")},
                      data={"response_format": "json", "language": langue})
    try:
        return str(reponse.json()["text"]).strip()
    except (ValueError, KeyError, TypeError) as e:
        raise Indisponible("reponse_moteur_invalide") from e


def synthetiser(texte: str) -> bytes:
    """Texte -> WAV par CrispASR (même requête que ai_engine/tts.py de Serena)."""
    if not texte or not texte.strip() or len(texte) > 5000:
        raise Indisponible("texte_invalide")
    corps = {"model": os.environ.get("BLACKOPS_TTS_MODELE", "kokoro"), "input": texte, "response_format": "wav"}
    if voix := os.environ.get("BLACKOPS_TTS_VOIX"):
        corps["voice"] = voix
    return _poster(_url("crispasr") + "/v1/audio/speech", json=corps).content
