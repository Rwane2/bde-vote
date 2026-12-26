from django.db import transaction

from campagnes.models import Candidature
from elections.models import Election, InscriptionElectorale

from .models import Bulletin


class VoteError(Exception):
    """Erreur métier affichable à l'électeur."""


@transaction.atomic
def enregistrer_vote(utilisateur, election, candidature=None):
    """Enregistre le vote en séparant « qui a voté » et « ce qui a été voté ».

    Les deux écritures se font dans une seule transaction. Le passage de « a_vote » à vrai est
    conditionnel (il n'aboutit qu'une fois), ce qui empêche un double vote simultané sur toutes les bases.
    """
    election = Election.objects.get(pk=election.pk)  # statut relu : le vote a pu être clôturé entre-temps
    if not election.vote_possible():
        raise VoteError("Le vote n'est pas ouvert actuellement.")
    if candidature is not None and (
            candidature.election_id != election.id
            or candidature.statut != Candidature.Statut.VALIDEE):
        raise VoteError("Cette liste n'est pas valide pour cette élection.")
    inscriptions = InscriptionElectorale.objects.filter(election=election, electeur=utilisateur)
    if not inscriptions.filter(a_vote=False).update(a_vote=True):
        if inscriptions.exists():
            raise VoteError("Vous avez déjà voté : votre vote est définitif.")
        raise VoteError("Vous n'êtes pas inscrit sur la liste électorale.")

    Bulletin.objects.create(election=election, candidature=candidature)
