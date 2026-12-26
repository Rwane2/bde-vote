from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Election(models.Model):
    class Statut(models.TextChoices):
        PREPARATION = "preparation", "En préparation"
        OUVERTE = "ouverte", "Vote ouvert"
        CLOTUREE = "cloturee", "Vote clôturé"
        PUBLIEE = "publiee", "Résultats publiés"

    titre = models.CharField(max_length=200)
    annee_universitaire = models.CharField(max_length=9, help_text="Ex : 2026-2027")
    debut_campagne = models.DateTimeField()
    fin_campagne = models.DateTimeField()
    debut_vote = models.DateTimeField()
    fin_vote = models.DateTimeField()
    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.PREPARATION)

    def clean(self):
        if not all([self.debut_campagne, self.fin_campagne, self.debut_vote, self.fin_vote]):
            return
        if not (self.debut_campagne < self.fin_campagne <= self.debut_vote < self.fin_vote):
            raise ValidationError(
                "Les dates doivent respecter : début campagne < fin campagne ≤ début vote < fin vote.")

    def vote_possible(self):
        """Vote autorisé : scrutin ouvert par l'admin ET horaire dans la plage fixée."""
        maintenant = timezone.now()
        return (self.statut == self.Statut.OUVERTE
                and self.debut_vote <= maintenant <= self.fin_vote)

    def __str__(self):
        return f"{self.titre} ({self.annee_universitaire})"


class InscriptionElectorale(models.Model):
    election = models.ForeignKey(Election, on_delete=models.CASCADE, related_name="inscrits")
    electeur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    a_vote = models.BooleanField("a voté", default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["election", "electeur"], name="un_electeur_par_election")
        ]

    def __str__(self):
        return f"{self.electeur} — {self.election}"
