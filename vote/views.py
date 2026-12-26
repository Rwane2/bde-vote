from django.shortcuts import redirect, render

from campagnes.models import Candidature
from comptes.decorators import role_required
from elections.models import InscriptionElectorale
from elections.utils import election_courante

from .services import VoteError, enregistrer_vote


def _msg(request, titre, texte, status=200, cachet=None):
    return render(request, "message.html",
                  {"titre": titre, "texte": texte, "cachet": cachet}, status=status)


@role_required("etudiant")
def voter(request):
    election = election_courante()
    if election is None:
        return _msg(request, "Pas d'élection", "Aucune élection n'est organisée pour le moment.")

    inscription = InscriptionElectorale.objects.filter(election=election, electeur=request.user).first()
    if inscription is None:
        return _msg(request, "Non inscrit", "Vous n'êtes pas sur la liste électorale.", 403)
    if inscription.a_vote:
        return _msg(request, "Vous avez déjà voté", "Votre vote est définitif et ne peut plus être modifié.",
                    cachet="A voté")
    if not election.vote_possible():
        return _msg(request, "Vote fermé",
                    f"Le vote n'est pas ouvert. Plage prévue : du {election.debut_vote:%d/%m/%Y à %H:%M} "
                    f"au {election.fin_vote:%d/%m/%Y à %H:%M}.")

    candidatures = election.candidatures.filter(statut=Candidature.Statut.VALIDEE)

    if request.method == "POST":
        choix = request.POST.get("choix", "")
        cand = None
        if choix != "blanc":
            cand = candidatures.filter(pk=choix).first() if choix.isdecimal() else None
            if cand is None:
                return render(request, "vote/vote.html", {
                    "election": election, "candidatures": candidatures,
                    "erreur": "Veuillez choisir une liste ou le vote blanc."})
        try:
            enregistrer_vote(request.user, election, cand)
        except VoteError as exc:
            return _msg(request, "Vote impossible", str(exc), 403)
        return redirect("merci")

    return render(request, "vote/vote.html", {"election": election, "candidatures": candidatures})


@role_required("etudiant")
def merci(request):
    election = election_courante()
    if not InscriptionElectorale.objects.filter(election=election, electeur=request.user, a_vote=True).exists():
        return redirect("voter")  # ne pas annoncer un vote qui n'a pas eu lieu
    return _msg(request, "Merci d'avoir voté",
                "Votre vote est enregistré. Il est anonyme et définitif.", cachet="Vote enregistré")
