"""Routes de l'API (section 11.4)."""
from django.urls import path
from . import perception_vues, vues

urlpatterns = [
    # Façade publique
    path("v1/chat/completions", vues.chat_completions, name="chat_completions"),
    path("v1/retour", vues.retour, name="retour"),
    path("v1/models", vues.lister_modeles, name="lister_modeles"),
    path("v1/health", vues.sante, name="sante"),
    path("v1/competences", vues.lister_competences, name="lister_competences"),

    # Son et image (perception/README.md)
    path("v1/audio/transcriptions", perception_vues.transcriptions),
    path("v1/audio/speech", perception_vues.parole),
    path("v1/audio/record", perception_vues.enregistrer),
    path("v1/vision", perception_vues.vision),
    path("v1/vision/capture", perception_vues.capture),

    # Administration (jeton admin + 127.0.0.1)
    path("v1/admin/competences", vues.admin_competences),
    path("v1/admin/competences/installer", vues.admin_installer),
    path("v1/admin/competences/<slug:slug>/entrainer", vues.admin_entrainer),
    path("v1/admin/competences/<slug:slug>/affiner", vues.admin_affiner),
    path("v1/admin/competences/<slug:slug>/activer", vues.admin_activer),
    path("v1/admin/competences/<slug:slug>/retour", vues.admin_retour),
    path("v1/admin/competences/<slug:slug>", vues.admin_supprimer),
    path("v1/admin/entrainements/<int:pk>", vues.admin_entrainement),
]
