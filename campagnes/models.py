from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from elections.models import Election

from .validateurs import valider_logo, valider_pdf


class Candidature(models.Model):
    class Statut(models.TextChoices):
        BROUILLON = "brouillon", "Brouillon"
        SOUMISE = "soumise", "Soumise à validation"
        A_CORRIGER = "corriger", "À corriger"
        VALIDEE = "validee", "Validée"
        REFUSEE = "refusee", "Refusée"

    election = models.ForeignKey(Election, on_delete=models.CASCADE, related_name="candidatures")
    nom_liste = models.CharField("nom de la liste", max_length=100)
    slogan = models.CharField(max_length=200, blank=True)
    logo = models.ImageField(upload_to="logos/", blank=True, validators=[valider_logo],
                             help_text="PNG, JPG ou WEBP, 2 Mo au maximum")
    membres = models.TextField(blank=True, help_text="Un membre par ligne")
    directeur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="candidatures",
        limit_choices_to={"role": "directeur"}, verbose_name="directeur de campagne")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.BROUILLON)
    commentaire_admin = models.TextField(
        "commentaire de l'administrateur", blank=True,
        help_text="Affiché au directeur quand la fiche est « À corriger ».")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["election", "directeur"], name="une_liste_par_directeur"),
            models.UniqueConstraint(fields=["election", "nom_liste"], name="nom_liste_unique"),
        ]

    def modifiable(self):
        # Verrouillée dès la soumission : l'administrateur valide exactement ce qu'il a lu.
        return (self.election.statut == Election.Statut.PREPARATION
                and self.statut in (self.Statut.BROUILLON, self.Statut.A_CORRIGER))

    def liste_membres(self):
        return [m.strip() for m in self.membres.splitlines() if m.strip()]

    def __str__(self):
        return self.nom_liste


class Programme(models.Model):
    class Validation(models.TextChoices):
        EN_REDACTION = "redaction", "En rédaction"
        EN_ATTENTE = "attente", "En attente de validation"
        VALIDE = "valide", "Validé"
        A_CORRIGER = "corriger", "À corriger"

    candidature = models.OneToOneField(Candidature, on_delete=models.CASCADE, related_name="programme")
    resume = models.TextField("résumé", blank=True)
    axes = models.TextField(blank=True, help_text="Un axe par ligne")
    document = models.FileField("document PDF", upload_to="programmes/", blank=True, validators=[valider_pdf],
                                help_text="10 Mo au maximum")
    statut_validation = models.CharField(
        max_length=10, choices=Validation.choices, default=Validation.EN_REDACTION)
    commentaire_admin = models.TextField("commentaire de l'administrateur", blank=True)

    def modifiable(self):
        return (self.candidature.election.statut == Election.Statut.PREPARATION
                and self.statut_validation in (self.Validation.EN_REDACTION, self.Validation.A_CORRIGER))

    def liste_axes(self):
        return [a.strip() for a in self.axes.splitlines() if a.strip()]

    def save(self, *args, **kwargs):
        # Règle : un programme ne peut plus être modifié une fois le vote ouvert
        if self.pk and self.candidature.election.statut != Election.Statut.PREPARATION:
            raise ValidationError("Programme verrouillé : le vote est ouvert ou terminé.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Programme de {self.candidature}"
