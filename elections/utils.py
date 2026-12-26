from django.db.models import Case, Value, When

from .models import Election


def election_courante():
    """L'élection affichée sur le site.

    1. celle dont le vote est ouvert : créer une autre élection ne doit jamais interrompre un vote ;
    2. sinon celle qui est clôturée et attend la publication de ses résultats ;
    3. sinon la plus récente (par date de vote).
    """
    priorite = Case(When(statut=Election.Statut.OUVERTE, then=Value(0)),
                    When(statut=Election.Statut.CLOTUREE, then=Value(1)),
                    default=Value(2))
    return Election.objects.order_by(priorite, "-debut_vote").first()


def election_des_resultats():
    """Préparer l'élection suivante ne fait pas disparaître les derniers résultats publiés."""
    election = election_courante()
    if election and election.statut == Election.Statut.PREPARATION:
        return Election.objects.filter(statut=Election.Statut.PUBLIEE).order_by("-debut_vote").first() or election
    return election
