"""Routage racine (section 11.4, 28.1)."""
from django.urls import path, include

urlpatterns = [
    path("", include("api.urls")),
]
