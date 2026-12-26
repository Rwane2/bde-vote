from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import F
from django.utils import timezone


class Utilisateur(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrateur"
        DIRECTEUR = "directeur", "Directeur de campagne"
        ETUDIANT = "etudiant", "Étudiant"

    matricule = models.CharField(max_length=30, unique=True)
    email = models.EmailField(unique=True)
    filiere = models.CharField("filière", max_length=100, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.ETUDIANT)
    doit_changer_mdp = models.BooleanField(
        "mot de passe provisoire", default=False,
        help_text="La personne devra choisir un nouveau mot de passe à sa prochaine connexion.")

    REQUIRED_FIELDS = ["email", "matricule"]

    def save(self, *args, **kwargs):
        # Le rôle décide seul des droits : les perdre ou les gagner suit toujours le rôle.
        # Exception à la création : « createsuperuser » crée un administrateur.
        if self._state.adding and self.is_superuser:
            self.role = self.Role.ADMIN
        self.is_staff = self.is_superuser = self.role == self.Role.ADMIN
        champs = kwargs.get("update_fields")
        if champs is not None and "role" in champs:
            kwargs["update_fields"] = {*champs, "is_staff", "is_superuser"}
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.matricule})"


class TentativeConnexion(models.Model):
    """Compteur d'échecs de connexion. « cle » est une empreinte : ni identifiant ni adresse en clair."""
    cle = models.CharField(max_length=64, unique=True)
    echecs = models.PositiveIntegerField(default=0)
    debut = models.DateTimeField(default=timezone.now, db_index=True)

    @classmethod
    def compter(cls, cle):
        essai, _ = cls.objects.get_or_create(cle=cle)
        cls.objects.filter(pk=essai.pk).update(echecs=F("echecs") + 1)
        return cls.objects.filter(pk=essai.pk).values_list("echecs", flat=True).first() or 1
