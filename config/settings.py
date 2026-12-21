"""Configuration Django de Black Ops (section 11.2, 28.2)."""
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("BLACKOPS_SECRET_KEY", "dev-a-changer")
DEBUG = os.environ.get("BLACKOPS_DEBUG", "0") == "1"
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "api",
    "modeles",
]

MIDDLEWARE = [
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("BLACKOPS_DB_NAME", "blackops"),
        "USER": os.environ.get("BLACKOPS_DB_USER", "blackops"),
        "PASSWORD": os.environ.get("BLACKOPS_DB_PASSWORD", ""),
        "HOST": os.environ.get("BLACKOPS_DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("BLACKOPS_DB_PORT", "5432"),
    }
}

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Chemins des données (hors base)
CHEMIN_CATALOGUE = BASE_DIR / "catalogue"
CHEMIN_SOCLE = BASE_DIR / "socle"
CHEMIN_COMPETENCES = BASE_DIR / "competences"
CHEMIN_CLES = BASE_DIR / "cles"
CHEMIN_MODELES = BASE_DIR / "modeles_fichiers"
CHEMIN_REFERENCES = BASE_DIR / "references"
CHEMIN_ORACLES = BASE_DIR / "oracles"

# Budgets (section 22.5)
BUDGET_RAM_API_OCTETS = 150 * 1024 * 1024
BUDGET_RAM_MODELES_OCTETS = 100 * 1024 * 1024
BUDGET_RAM_ENTRAINEMENT_OCTETS = 200 * 1024 * 1024
TAILLE_MAX_MODELE_OCTETS = 10 * 1024 * 1024
