"""Vues de l'API (façade + administration). Section 10 et 11.4.

Chaque vue est un squelette : la logique est à coder selon l'ordre de la
section 8 et les décisions de la section 27.
"""
from __future__ import annotations

import json
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods


def _json(data, status=200):
    return JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})


def _authentifier(request):
    """Retourne le client à partir du jeton (section 11.1, 14)."""
    jeton = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not jeton:
        return None
    # TODO (étape 10) : lookup dans Client (jeton_hash)
    return None


@csrf_exempt
@require_http_methods(["POST"])
def chat_completions(request):
    """Seule entrée de travail (section 10, 11.4)."""
    client = _authentifier(request)
    if client is None:
        return _json({"erreur": "jeton_invalide"}, 401)
    try:
        corps = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _json({"erreur": "json_invalide"}, 400)

    # TODO (étapes 6–7, 12, 14, 16–18) : entree -> masquage -> routeur ->
    # orchestrateur -> filtre -> assembleur -> verificateur -> audit -> reponse.
    # La reponse doit exposer choices[0].message.content ET tool_calls (joint J8).
    return _json({
        "id": "chatcmpl-000",
        "object": "chat.completion",
        "model": "blackops",
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": ""},
            "finish_reason": "stop",
        }],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    })


@require_http_methods(["GET"])
def lister_modeles(request):
    return _json({"object": "list", "data": [{"id": "blackops", "object": "model"}]})


@require_http_methods(["GET"])
def sante(request):
    """Modèles chargés, tâches en cours, file d'entraînement (section 11.4, 22.5)."""
    return _json({
        "ok": True,
        "modeles_charges": [],
        "taches_en_cours": 0,
        "entrainement_conseille": False,
        "ram_utilisee_octets": 0,
    })


@require_http_methods(["GET"])
def lister_competences(request):
    """Section 24.2 : compétences découvertes, actions, modèle, chemins."""
    return _json({"competences": []})


# --------------------------------------------------------------------------- #
# Administration
# --------------------------------------------------------------------------- #

def _admin_requis(request):
    if request.META.get("REMOTE_ADDR") not in ("127.0.0.1", "::1"):
        return False
    jeton = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    return jeton == "jeton-admin-de-dev"  # TODO : table Client + rôle admin


@csrf_exempt
@require_http_methods(["GET", "POST"])
def admin_competences(request):
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    return _json({"competences": []})


@csrf_exempt
@require_http_methods(["POST"])
def admin_installer(request):
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    # TODO (étape 24) : valider .gy (format_gy.lire_gy), taille, empreinte, env_hash, eval
    return _json({"statut": "a_coder"}, 501)


@csrf_exempt
@require_http_methods(["POST"])
def admin_entrainer(request, slug):
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    # TODO (étapes 5, 22–23, 27) : créer Entrainement, enfiler dans FileTravail
    return _json({"statut": "a_coder", "competence": slug}, 501)


@csrf_exempt
@require_http_methods(["POST"])
def admin_affiner(request, slug):
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    return _json({"statut": "a_coder", "competence": slug}, 501)


@csrf_exempt
@require_http_methods(["POST"])
def admin_activer(request, slug):
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    return _json({"statut": "a_coder", "competence": slug}, 501)


@csrf_exempt
@require_http_methods(["POST"])
def admin_retour(request, slug):
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    return _json({"statut": "a_coder", "competence": slug}, 501)


@csrf_exempt
@require_http_methods(["DELETE"])
def admin_supprimer(request, slug):
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    return _json({"statut": "a_coder", "competence": slug}, 501)


@require_http_methods(["GET"])
def admin_entrainement(request, pk):
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    return _json({"statut": "a_coder", "id": pk}, 501)
