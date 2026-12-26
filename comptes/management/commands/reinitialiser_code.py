"""Téléphone et codes de secours perdus : python manage.py reinitialiser_code IDENTIFIANT"""
from django.core.management.base import BaseCommand, CommandError

from comptes.models import CodeAdministrateur


class Command(BaseCommand):
    help = "Efface le code à 6 chiffres d'un administrateur, qui devra relier un nouveau téléphone."

    def add_arguments(self, parser):
        parser.add_argument("identifiant")

    def handle(self, *args, identifiant, **opts):
        n, _ = CodeAdministrateur.objects.filter(user__username=identifiant).delete()
        if not n:
            raise CommandError("Aucun code à 6 chiffres pour cet identifiant.")
        self.stdout.write(self.style.SUCCESS(f"Code effacé pour {identifiant}."))
