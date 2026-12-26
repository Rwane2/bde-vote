from .models import Election


def election_courante():
    """L'élection la plus récente (par date de vote)."""
    return Election.objects.order_by("-debut_vote").first()
