"""Protections transversales : essais de connexion, en-têtes HTTP, étapes obligatoires, CSV."""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.crypto import salted_hmac
from django.utils.http import urlencode

from .demo import MOTS_DE_PASSE_PUBLICS
from .models import CodeAdministrateur, EchecConnexion, TentativeConnexion

ESSAIS_MAX = 5
DUREE_BLOCAGE = timedelta(minutes=15)
SESSION_VERIFIEE = "code_verifie"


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
        TentativeConnexion.purger(DUREE_BLOCAGE)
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
        # Ordinateur partagé : le navigateur ne garde pas de copie des pages d'une personne connectée.
        if hasattr(request, "user") and request.user.is_authenticated:
            reponse.headers.setdefault("Cache-Control", "no-store, private")
        return reponse


class EtapesObligatoires:
    """Ce qu'une personne connectée doit faire avant tout autre usage, dans cet ordre :

    1. un administrateur saisit le code de son téléphone ;
    2. un mot de passe attribué par l'administration est remplacé ;
    3. un administrateur sans code relie son téléphone (obligatoire en production).
    """

    TOUJOURS = {"logout", "admin:logout", "confidentialite"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def etape(self, request):
        user = request.user
        admin = user.role == user.Role.ADMIN
        code = CodeAdministrateur.objects.filter(user=user, confirme=True).first() if admin else None
        if code and request.session.get(SESSION_VERIFIEE) != code.pk:
            return "demander_code"
        if user.doit_changer_mdp:
            return "changer_mdp"
        if admin and code is None and settings.CODE_ADMIN_OBLIGATOIRE:
            return "activer_code"
        return None

    def process_view(self, request, vue, args, kwargs):
        nom = request.resolver_match.view_name
        if (not request.user.is_authenticated or nom in self.TOUJOURS
                or request.path.startswith(settings.STATIC_URL)):
            return None
        etape = self.etape(request)
        if etape is None or etape == nom:
            return None
        if etape == "demander_code" and request.method == "GET":
            return redirect(f"{reverse(etape)}?{urlencode({'next': request.get_full_path()})}")
        return redirect(etape)


def cellule_csv(valeur):
    """Empêche Excel d'exécuter comme formule un texte saisi par un utilisateur (=, +, -, @)."""
    if isinstance(valeur, str) and valeur.lstrip()[:1] in ("=", "+", "-", "@") or str(valeur)[:1] in ("\t", "\r"):
        return "'" + str(valeur)
    return valeur
