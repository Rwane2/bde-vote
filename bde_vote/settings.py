import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Mode développement avec manage.py ; mode production par défaut avec un vrai serveur (voir wsgi.py).
DEBUG = os.environ.get("DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me" if DEBUG else "")
if not DEBUG and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith("dev-only")):
    raise ImproperlyConfigured(
        "En production, définissez SECRET_KEY avec une valeur aléatoire d'au moins 50 caractères (voir README, partie 7).")


def _liste(nom, defaut=""):
    return [x.strip() for x in os.environ.get(nom, defaut).split(",") if x.strip()]


ALLOWED_HOSTS = _liste("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = _liste("CSRF_TRUSTED_ORIGINS")
# Nombre de serveurs de confiance devant Django (1 avec Nginx). Laisser 0 si Django est exposé directement.
NB_PROXYS = int(os.environ.get("NB_PROXYS", "0"))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "comptes",
    "elections",
    "campagnes",
    "vote",
    "resultats",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "comptes.securite.EntetesSecurite",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "comptes.securite.EtapesObligatoires",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

if not DEBUG:  # runserver sert déjà les fichiers statiques en développement
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "bde_vote.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "comptes.context.ecole",
            ],
        },
    },
]

WSGI_APPLICATION = "bde_vote.wsgi.application"

# Base de données : SQLite par défaut, PostgreSQL ou MySQL via variables d'environnement
_DB = os.environ.get("DB_ENGINE", "sqlite")
if _DB in ("postgres", "mysql"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql" if _DB == "postgres" else "django.db.backends.mysql",
            "NAME": os.environ.get("DB_NAME", "bde_vote"),
            "USER": os.environ.get("DB_USER", "bde_vote"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": os.environ.get("DB_HOST", "localhost"),
            "PORT": os.environ.get("DB_PORT", ""),
        }
    }
else:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3",
        # Les votes simultanés attendent leur tour au lieu d'échouer (« database is locked »).
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"}}}

AUTH_USER_MODEL = "comptes.Utilisateur"
AUTHENTICATION_BACKENDS = ["comptes.securite.ConnexionLimitee"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "comptes.demo.MotDePassePublic"},
]

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Dakar"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Sessions courtes : les ordinateurs du campus sont partagés
SESSION_COOKIE_AGE = 2 * 60 * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# Code à 6 chiffres sur téléphone : obligatoire pour les administrateurs en production, au choix en développement
CODE_ADMIN_OBLIGATOIRE = os.environ.get("CODE_ADMIN_OBLIGATOIRE", "0" if DEBUG else "1") == "1"

# HTTPS obligatoire en production (HTTPS=0 uniquement pour un essai sur votre propre ordinateur)
if not DEBUG and os.environ.get("HTTPS", "1") == "1":
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 30 * 24 * 60 * 60
    if NB_PROXYS:
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "handlers": {"journal": {"class": "logging.StreamHandler", "level": "ERROR",
                             "filters": ["production"]}},
    "filters": {"production": {"()": "django.utils.log.RequireDebugFalse"}},
    "loggers": {"django": {"handlers": ["journal"]}},
}

# Tests uniquement : hachage rapide des mots de passe
if sys.argv[1:2] == ["test"]:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "accueil"
LOGOUT_REDIRECT_URL = "login"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Identité de l'école (source : https://dit.sn/). Les images viennent du site du DIT et sont
# copiées dans static/img/ : pour en changer, remplacez le fichier ou son chemin ci-dessous.
ECOLE = {
    "nom": "Dakar Institute of Technology",
    "sigle": "DIT",
    "slogan": "Codez votre futur !",
    "logo": "/static/img/logo-dit.png",
    "icone": "/static/img/icone-dit.png",
    "photo_connexion": "/static/img/campus.webp",
    "photo_accueil": "/static/img/etudiants.webp",
    "site": "https://dit.sn/",
    "page_bde": "https://dit.sn/bureau-des-etudiants/",
    "adresse": "Immeuble 46, Cité Keur Gorgui, Dakar, Sénégal",
    "email": "info@dit.sn",
    "whatsapp": "+221 77 308 92 92",
    "reseaux": [
        {"nom": "Facebook", "url": "https://www.facebook.com/DITSenegal/"},
        {"nom": "X", "url": "https://twitter.com/DITSenegal"},
        {"nom": "Instagram", "url": "https://www.instagram.com/ditdakar/"},
        {"nom": "LinkedIn", "url": "https://www.linkedin.com/school/dakardit/"},
    ],
    # Photos et légendes tirées de https://dit.sn/bureau-des-etudiants/
    "galerie": [
        {"url": "/static/img/bde-bureau.webp",
         "titre": "Renouvellement du Bureau Exécutif",
         "texte": "Le 27 janvier 2025, les étudiants élisent leur nouveau Bureau Exécutif à l'issue d'une campagne dynamique."},
        {"url": "/static/img/bde-sensat.webp",
         "titre": "Visite pédagogique à SENSAT",
         "texte": "Le 29 juillet 2025, immersion dans l'observation de la Terre et les données spatiales."},
        {"url": "/static/img/bde-plage.webp",
         "titre": "Journée d'intégration à Voile d'Or",
         "texte": "Le 12 juillet 2025, jeux collectifs et pique-nique pour se retrouver hors du campus."},
        {"url": "/static/img/bde-ndogou.webp",
         "titre": "Iftar collectif",
         "texte": "Le 19 mars 2025, un repas partagé pour la rupture du jeûne."},
    ],
}
