from django.shortcuts import render

from comptes.decorators import role_required

from .utils import election_courante


@role_required("admin")
def participation(request):
    election = election_courante()
    inscrits = votants = 0
    if election:
        inscrits = election.inscrits.count()
        votants = election.inscrits.filter(a_vote=True).count()
    taux = round(100 * votants / inscrits, 1) if inscrits else 0
    return render(request, "elections/participation.html", {
        "election": election, "inscrits": inscrits, "votants": votants, "taux": taux})
