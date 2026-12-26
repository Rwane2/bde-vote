"""Protections transversales : essais de connexion, en-têtes HTTP, mot de passe provisoire, CSV."""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .demo import MOTS_DE_PASSE_PUBLICS
from .models import EchecConnexion, TentativeConnexion

ESSAIS_MAX = 5
DUREE_BLOCAGE = timedelta(minutes=15)


def adresse_ip(request):
    """Adresse du visiteur. X-Forwarded-For est falsifiable : on ne le lit que si le site est
    derrière NB_PROXYS serveurs de confiance, et en comptant depuis la fin."""
    if request is None:
        return ""
    if settings.NB_PROXYS:
        chaine = [x.strip() for x in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if x.strip()]
        if len(chaine) >= settings.NB_PROXYS:
            return chaine[-settings.NB_PROXYS]
    return request.META.get("REMOTE_ADDR", "")


class ConnexionLimitee(ModelBackend):
    """Au plus ESSAIS_MAX échecs par identifiant et par adresse en 15 minutes (/connexion/ et /admin/).

    Le compteur combine identifiant ET adresse : un tiers ne peut pas bloquer le compte d'un
    électeur depuis chez lui, et une salle entière du campus n'est pas bloquée par une personne.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None
        adresse = adresse_ip(request)
        cle = salted_hmac("connexion", f"{username.strip().lower()}|{adresse}",
                          algorithm="sha256").hexdigest()
        TentativeConnexion.objects.filter(debut__lt=timezone.now() - DUREE_BLOCAGE).delete()
        # L'essai est compté AVANT la vérification : des requêtes simultanées ne passent pas à travers.
        essais = TentativeConnexion.compter(cle)
        if essais > ESSAIS_MAX:
            EchecConnexion.noter(username, adresse, bloque=True)
            raise PermissionDenied
        user = None
        if settings.DEBUG or password not in MOTS_DE_PASSE_PUBLICS:  # mots de passe de démo : jamais en production
            user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is None:
            EchecConnexion.noter(username, adresse, bloque=essais >= ESSAIS_MAX)
        else:
            TentativeConnexion.objects.filter(cle=cle).delete()
        return user


CSP = "; ".join([
    "default-src 'self'", "img-src 'self' data:", "style-src 'self' 'unsafe-inline'", "script-src 'self'",
    "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'"])


class EntetesSecurite:
    """Le navigateur ne charge que des fichiers du site : un script injecté ne s'exécute pas."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        reponse = self.get_response(request)
        # Exception : le lecteur PDF intégré des navigateurs ne fonctionne pas sous cette règle.
        if not reponse.get("Content-Type", "").startswith("application/pdf"):
            reponse.headers.setdefault("Content-Security-Policy", CSP)
        reponse.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return reponse


class MotDePasseProvisoire:
    """Un mot de passe attribué par l'administration doit être remplacé avant tout autre usage."""

    AUTORISEES = {"changer_mdp", "logout"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, vue, args, kwargs):
        if (request.user.is_authenticated and request.user.doit_changer_mdp
                and request.resolver_match.view_name not in self.AUTORISEES
                and not request.path.startswith(settings.STATIC_URL)):
            return redirect("changer_mdp")
        return None


def cellule_csv(valeur):
    """Empêche Excel d'exécuter comme formule un texte saisi par un utilisateur (=, +, -, @)."""
    if isinstance(valeur, str) and valeur.lstrip()[:1] in ("=", "+", "-", "@") or str(valeur)[:1] in ("\t", "\r"):
        return "'" + str(valeur)
    return valeur
