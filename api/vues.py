"""Vues de l'API (façade + administration). Section 10 et 11.4.

Chaque vue est un squelette : la logique est à coder selon l'ordre de la
section 8 et les décisions de la section 27.
"""
from __future__ import annotations

import hmac
import json
import os

from api.canaux import noter_non_servie, repondre
from moteur.chaine import Refus
from moteur.cibles_agent import CANAUX, signaler
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods


def _json(data, status=200):
    return JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})


def _jeton_egal(recu, attendu):
    return bool(attendu) and hmac.compare_digest(recu.encode(), attendu.encode())


def _jeton_attendu(client):
    """Variable d'environnement, sinon cles/jetons.json : {"serena": "…", "agentgy": "…"}."""
    jeton = os.environ.get(f"BLACKOPS_JETON_{client.upper()}", "")
    if jeton:
        return jeton
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cles", "jetons.json"), encoding="utf-8") as f:
            return str(json.load(f).get(client, ""))
    except (OSError, ValueError, AttributeError):
        return ""


def _client_local(request, corps):
    """Serena et l'agent en « moteur local » n'envoient aucun jeton : acceptés depuis la machine seule.

    BLACKOPS_LOCAL_SANS_JETON=0 désactive. Sans jeton, on prend le client le plus restreint
    (agentgy : aucune suppression), sauf s'il y a des outils (seule Serena en envoie).
    """
    if os.environ.get("BLACKOPS_LOCAL_SANS_JETON", "1") == "0" or "Authorization" in request.headers:
        return None
    # Un navigateur (page web tierce) envoie Origin : refusé. Un proxy ferait passer un distant pour local.
    if "Origin" in request.headers or "X-Forwarded-For" in request.headers:
        return None
    if request.META.get("REMOTE_ADDR") not in ("127.0.0.1", "::1"):
        return None
    return "serena" if corps.get("tools") else "agentgy"


def _authentifier(request):
    """Retourne le client à partir du jeton (section 11.1, 14)."""
    jeton = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not jeton:
        return None
    # Jetons lus dans l'environnement, en attendant la table Client (étape 10)
    for client in ("serena", "agentgy"):
        if _jeton_egal(jeton, _jeton_attendu(client)):
            return client
    return None


@csrf_exempt
@require_http_methods(["POST"])
def chat_completions(request):
    """Seule entrée de travail (section 10, 11.4)."""
    try:
        corps = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        corps = None
    client = _authentifier(request) or _client_local(request, corps if isinstance(corps, dict) else {})
    if client is None:
        return _json({"erreur": "jeton_invalide"}, 401)
    if corps is None:
        return _json({"erreur": "json_invalide"}, 400)

    if not isinstance(corps, dict):
        return _json({"erreur": "messages_invalides"}, 400)
    try:
        message = repondre(corps, client)
    except Refus as e:
        motif = str(e)
        noter_non_servie(corps, client, motif)
        statut = 400 if motif == "messages_invalides" else 422
        return _json({"erreur": motif, "error": {"message": f"Black Ops : {motif}", "type": "black_ops", "code": motif}}, statut)
    return _json({
        "id": "chatcmpl-000",
        "object": "chat.completion",
        "model": "blackops",
        "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    })


@csrf_exempt
@require_http_methods(["POST"])
def retour(request):
    """Issue d'un script exécuté par le client : {demande, entree, issue: reussi|echec, erreur}."""
    try:
        corps = json.loads(request.body or b"{}")
        demande, entree, resultat = corps["demande"], corps["entree"], corps["issue"]
        valide = isinstance(demande, str) and entree in CANAUX and resultat in ("reussi", "echec")
    except (ValueError, KeyError, TypeError):
        valide = False
    client = _authentifier(request) or _client_local(request, {})
    if client is None:
        return _json({"erreur": "jeton_invalide"}, 401)
    if not valide:
        return _json({"erreur": "retour_invalide"}, 400)
    return _json({"note": signaler(client, demande, entree, resultat, str(corps.get("erreur", "")))})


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
    return _jeton_egal(jeton, os.environ.get("BLACKOPS_JETON_ADMIN", ""))  # TODO : table Client


@csrf_exempt
@require_http_methods(["GET", "POST"])
def admin_competences(request):
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    return _json({"competences": []})


@csrf_exempt
@require_http_methods(["POST"])
def admin_installer(request):
    """Installe un .gy (octets bruts ou champ multipart `gy`) comme version candidate (11.6)."""
    if not _admin_requis(request):
        return _json({"erreur": "interdit"}, 403)
    from django.conf import settings
    from django.db import IntegrityError, transaction

    from modeles.format_gy import MAX_OCTETS
    from modeles.models import Competence, VersionModele
    from modeles.paquet import installer_paquet

    try:
        annonce = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        annonce = 0
    if annonce > MAX_OCTETS + 64 * 1024:  # marge pour l'enveloppe multipart
        return _json({"erreur": "paquet_trop_gros"}, 413)
    if request.FILES.get("gy") is not None:
        octets = request.FILES["gy"].read()
    else:
        octets = request.body
    if not octets:
        return _json({"erreur": "paquet_vide"}, 400)

    try:
        env_hash = (settings.CHEMIN_CATALOGUE / "env_hash.txt").read_text().strip()
    except OSError:
        return _json({"erreur": "catalogue_absent"}, 500)

    try:
        info = installer_paquet(octets, env_hash, settings.CHEMIN_COMPETENCES)
    except ValueError as e:
        return _json({"erreur": "paquet_rejete", "motif": str(e)}, 422)

    try:
        with transaction.atomic():
            competence, _ = Competence.objects.get_or_create(slug=info["competence"])
            VersionModele.objects.create(
                competence=competence, numero=info["numero"], mode="initial",
                chemin=info["chemin"], empreinte=info["empreinte"],
                taille_octets=info["taille_octets"], env_hash=info["env_hash"],
                score_eval=info["score_eval"], statut="candidat", socle=info["socle"],
            )
    except IntegrityError:
        os.remove(info["chemin"])
        return _json({"erreur": "version_deja_enregistree"}, 409)

    return _json({
        "statut": "candidat",
        "competence": info["competence"],
        "version": info["numero"],
        "empreinte": info["empreinte"],
        "taille_octets": info["taille_octets"],
    }, 201)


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
