"""Comptes de démonstration : leurs mots de passe sont publics (README), donc interdits en production."""
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError

MDP_ADMIN, MDP_DIRECTEUR, MDP_ETUDIANT = "admin12345", "directeur123", "etudiant123"
MOTS_DE_PASSE_PUBLICS = {MDP_ADMIN, MDP_DIRECTEUR, MDP_ETUDIANT}
COMPTES = {"admin": MDP_ADMIN, "DIR001": MDP_DIRECTEUR, "DIR002": MDP_DIRECTEUR,
           **{f"ETU00{i}": MDP_ETUDIANT for i in range(1, 6)}}


class MotDePassePublic:
    """Refuse ces mots de passe dès leur choix (voir AUTH_PASSWORD_VALIDATORS).

    Sinon le changement réussit, puis la connexion échoue en production sans que la personne sache pourquoi.
    """

    def validate(self, password, user=None):
        if password in MOTS_DE_PASSE_PUBLICS:
            raise ValidationError(
                "Ce mot de passe est public : il figure dans la documentation du projet. Choisissez-en un autre.",
                code="mot_de_passe_public")

    def get_help_text(self):
        return "Votre mot de passe ne peut pas être un mot de passe de démonstration."


def comptes_ouverts():
    """Identifiants des comptes actifs qui acceptent encore leur mot de passe public."""
    from .models import Utilisateur
    return sorted(u.username for u in Utilisateur.objects.filter(username__in=COMPTES, is_active=True)
                  if u.check_password(COMPTES[u.username]))


def base_de_demonstration():
    """Vrai si la base est vide ou ne contient que des comptes de démonstration intacts."""
    from .models import Utilisateur
    if Utilisateur.objects.exclude(username__in=COMPTES).exists():
        return False
    return all(u.check_password(COMPTES[u.username]) for u in Utilisateur.objects.all())


def refuser_en_production():
    """Appelée au démarrage d'un vrai serveur (wsgi.py, asgi.py)."""
    if settings.DEBUG:
        return
    ouverts = comptes_ouverts()
    if ouverts:
        raise ImproperlyConfigured(
            "Démarrage refusé : ces comptes acceptent encore un mot de passe de démonstration, connu de tous : "
            f"{', '.join(ouverts)}. Partez d'une base vide, ou changez leur mot de passe avec : "
            "python manage.py changepassword IDENTIFIANT")
