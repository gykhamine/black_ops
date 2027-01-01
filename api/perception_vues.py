"""Routes son et image. Même authentification que /v1/chat/completions."""
from __future__ import annotations

import json

from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from perception import Indisponible, image, son

from .vues import _authentifier, _client_local, _json


def _route(jeton_obligatoire: bool = False):
    def decorer(vue):
        @csrf_exempt
        @require_http_methods(["POST"])
        def enveloppe(request):
            client = _authentifier(request)
            if client is None and not jeton_obligatoire:
                client = _client_local(request, {})
            if client is None:
                return _json({"erreur": "jeton_invalide"}, 401)
            try:
                return vue(request)
            except Indisponible as e:
                return _json({"erreur": str(e)}, 422)
        return enveloppe
    return decorer


def _corps(request) -> dict:
    try:
        corps = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError) as e:
        raise Indisponible("json_invalide") from e
    if not isinstance(corps, dict):
        raise Indisponible("json_invalide")
    return corps


def _fichier(request, maximum: int) -> bytes:
    fichier = request.FILES.get("file")
    if fichier is None or fichier.size > maximum:
        raise Indisponible("fichier_invalide")
    return fichier.read()


@_route()
def transcriptions(request):
    octets = _fichier(request, son.OCTETS_MAX)
    return _json({"text": son.transcrire(octets, request.POST.get("language", "auto"), request.POST.get("moteur"))})


@_route()
def parole(request):
    texte = _corps(request).get("input")
    if not isinstance(texte, str):
        raise Indisponible("texte_invalide")
    return HttpResponse(son.synthetiser(texte), content_type="audio/wav")


@_route(jeton_obligatoire=True)
def enregistrer(request):
    try:
        secondes = float(_corps(request).get("secondes", 5))
    except (TypeError, ValueError) as e:
        raise Indisponible("duree_invalide") from e
    return _json({"text": son.transcrire(son.enregistrer(secondes))})


@_route()
def vision(request):
    return _json(image.analyser(_fichier(request, image.OCTETS_MAX), request.POST.get("langues", "fra+eng")))


@_route(jeton_obligatoire=True)
def capture(request):
    camera = _corps(request).get("camera", 0)
    if not isinstance(camera, int) or not 0 <= camera < 16:
        raise Indisponible("camera_invalide")
    return _json(image.analyser(image.capturer(camera)))
