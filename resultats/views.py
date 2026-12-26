import csv

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.shortcuts import render

from campagnes.models import Candidature
from comptes.decorators import role_required
from comptes.securite import cellule_csv
from elections.models import Election
from elections.utils import election_des_resultats
from vote.models import Bulletin


def peut_voir(user, election):
    """Aucun résultat avant la clôture ; après clôture, seul l'admin voit ; puis tout le monde."""
    if election.statut == Election.Statut.PUBLIEE:
        return True
    return election.statut == Election.Statut.CLOTUREE and user.role == "admin"


def calculer(election):
    lignes = list(
        Candidature.objects.filter(election=election, statut=Candidature.Statut.VALIDEE)
        .annotate(voix=Count("bulletins")).order_by("-voix", "nom_liste"))
    blancs = Bulletin.objects.filter(election=election, candidature__isnull=True).count()
    exprimes = sum(l.voix for l in lignes)
    total = exprimes + blancs
    for l in lignes:
        l.pct = round(100 * l.voix / total, 1) if total else 0
    inscrits = election.inscrits.count()
    votants = election.inscrits.filter(a_vote=True).count()
    return {
        "lignes": lignes, "blancs": blancs,
        "pct_blancs": round(100 * blancs / total, 1) if total else 0,
        "total": total, "inscrits": inscrits, "votants": votants,
        "taux": round(100 * votants / inscrits, 1) if inscrits else 0,
    }


@login_required
def resultats(request):
    election = election_des_resultats()
    if election is None or not peut_voir(request.user, election):
        return render(request, "message.html", {
            "titre": "Résultats indisponibles",
            "texte": "Aucun résultat n'est visible pour le moment."})
    return render(request, "resultats/resultats.html", {
        "election": election, **calculer(election)})


@role_required("admin")
def export_resultats(request):
    election = election_des_resultats()
    if election is None or not peut_voir(request.user, election):
        raise PermissionDenied
    data = calculer(election)
    rep = HttpResponse(content_type="text/csv; charset=utf-8")
    rep["Content-Disposition"] = f'attachment; filename="resultats-{election.annee_universitaire}.csv"'
    rep.write("\ufeff")
    w = csv.writer(rep, delimiter=";")
    w.writerow(["Liste", "Voix", "Pourcentage"])
    for l in data["lignes"]:
        w.writerow([cellule_csv(l.nom_liste), l.voix, l.pct])
    w.writerow(["Vote blanc", data["blancs"], data["pct_blancs"]])
    w.writerow([])
    w.writerow(["Inscrits", data["inscrits"]])
    w.writerow(["Votants", data["votants"]])
    w.writerow(["Participation (%)", data["taux"]])
    return rep
