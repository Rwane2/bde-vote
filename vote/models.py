import uuid

from django.db import models

from campagnes.models import Candidature
from elections.models import Election


class Bulletin(models.Model):
    """Bulletin anonyme.

    VOLONTAIREMENT : aucun lien vers l'électeur, aucun horodatage, identifiant aléatoire
    (UUID) pour qu'on ne puisse pas déduire l'ordre des votes.
    candidature = NULL  →  vote blanc.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    election = models.ForeignKey(Election, on_delete=models.CASCADE, related_name="bulletins")
    candidature = models.ForeignKey(
        Candidature, null=True, blank=True, on_delete=models.PROTECT, related_name="bulletins")
