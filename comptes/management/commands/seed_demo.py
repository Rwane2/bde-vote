"""Données de démonstration (DÉVELOPPEMENT UNIQUEMENT) : python manage.py seed_demo"""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from campagnes.models import Candidature, Programme
from comptes.demo import MDP_ADMIN, MDP_DIRECTEUR, MDP_ETUDIANT, base_de_demonstration
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale


class Command(BaseCommand):
    help = "Crée un admin, 2 directeurs, 2 listes validées et 5 étudiants de test."

    @transaction.atomic
    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError("Refusé en production : les mots de passe de démonstration sont publics.")
        # Le contrôle ci-dessus dépend d'un réglage qu'on peut oublier ; celui-ci regarde la base elle-même.
        if not base_de_demonstration():
            raise CommandError(
                "Refusé, rien n'a été modifié : la base contient déjà de vrais comptes, ou un compte de "
                "démonstration dont le mot de passe a été changé. Cette commande ne s'utilise que sur une base vide.")
        now = timezone.now()
        admin, cree = Utilisateur.objects.get_or_create(
            username="admin", defaults=dict(matricule="ADM001", email="admin@bde.test",
                                           first_name="Admin", last_name="BDE", role="admin"))
        if cree:  # ne jamais toucher à un compte existant
            admin.set_password(MDP_ADMIN)
            admin.save()

        e, _ = Election.objects.get_or_create(
            titre="Élection du BDE du DIT", annee_universitaire="2026-2027",
            defaults=dict(debut_campagne=now - timedelta(days=7), fin_campagne=now - timedelta(hours=1),
                          debut_vote=now, fin_vote=now + timedelta(days=1)))

        for i, nom in enumerate(["Avenir", "Horizon"], start=1):
            d, cree = Utilisateur.objects.get_or_create(
                username=f"DIR00{i}", defaults=dict(matricule=f"DIR00{i}", email=f"dir{i}@bde.test",
                                                   first_name=f"Directeur{i}", last_name="Test", role="directeur"))
            if cree:
                d.set_password(MDP_DIRECTEUR)
                d.save()
            c, _ = Candidature.objects.get_or_create(
                election=e, directeur=d,
                defaults=dict(nom_liste=nom, slogan=f"Ensemble pour {nom}", statut="validee",
                              membres="Membre 1\nMembre 2\nMembre 3"))
            Programme.objects.get_or_create(candidature=c, defaults=dict(
                resume=f"Programme de la liste {nom}.", axes="Vie associative\nSport\nCulture",
                statut_validation="valide"))

        for i in range(1, 6):
            s, cree = Utilisateur.objects.get_or_create(
                username=f"ETU00{i}", defaults=dict(matricule=f"ETU00{i}", email=f"etu{i}@bde.test",
                                                   first_name=f"Etudiant{i}", last_name="Test",
                                                   filiere="Big Data", role="etudiant"))
            if cree:
                s.set_password(MDP_ETUDIANT)
                s.save()
            InscriptionElectorale.objects.get_or_create(election=e, electeur=s)

        self.stdout.write(self.style.SUCCESS(
            "OK — admin/admin12345, DIR001/directeur123, ETU001/etudiant123. "
            "Ouvrez le vote depuis /admin/ (Élections → action « Ouvrir le vote »)."))
