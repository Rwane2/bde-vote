from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from comptes.decorators import role_required
from elections.utils import election_courante

from .forms import CandidatureForm, ProgrammeForm
from .models import Candidature, Programme


@login_required
def liste_listes(request):
    election = election_courante()
    candidatures = []
    if election:
        candidatures = election.candidatures.filter(statut=Candidature.Statut.VALIDEE)
    return render(request, "campagnes/liste.html", {"election": election, "candidatures": candidatures})


@login_required
def detail_liste(request, pk):
    cand = get_object_or_404(Candidature, pk=pk)
    proprietaire = request.user == cand.directeur or request.user.role == "admin"
    if cand.statut != Candidature.Statut.VALIDEE and not proprietaire:
        return render(request, "message.html", {
            "titre": "Liste indisponible", "texte": "Cette liste n'est pas (encore) publiée."}, status=404)
    programme = getattr(cand, "programme", None)
    programme_visible = bool(programme) and (
        programme.statut_validation == Programme.Validation.VALIDE or proprietaire)
    return render(request, "campagnes/detail.html", {
        "cand": cand, "programme": programme, "programme_visible": programme_visible})


@login_required
def fichier_protege(request, chemin):
    """Sert logos et programmes en vérifiant les droits : un document non validé reste privé."""
    cand = Candidature.objects.filter(logo=chemin).first()
    fichier, publie = (cand.logo, True) if cand else (None, False)
    if cand is None:
        prog = Programme.objects.select_related("candidature").filter(document=chemin).first()
        if prog is None:
            raise Http404
        cand, fichier = prog.candidature, prog.document
        publie = prog.statut_validation == Programme.Validation.VALIDE
    publie = publie and cand.statut == Candidature.Statut.VALIDEE
    if not (publie or request.user == cand.directeur or request.user.role == "admin"):
        raise Http404
    try:
        reponse = FileResponse(fichier.open("rb"))
    except FileNotFoundError as exc:
        raise Http404 from exc
    if fichier == cand.logo and publie:  # connexion lente : un logo publié peut être gardé 10 minutes
        reponse["Cache-Control"] = "private, max-age=600"
    return reponse


@role_required("directeur")
def ma_fiche(request):
    election = election_courante()
    cand = Candidature.objects.filter(directeur=request.user, election=election).first() if election else None
    if cand is None:
        return render(request, "message.html", {
            "titre": "Aucune liste", "texte": "Aucune liste n'est rattachée à votre compte pour cette élection."})
    editable = cand.modifiable()
    form = CandidatureForm(request.POST or None, request.FILES or None, instance=cand)
    if not editable:
        for champ in form.fields.values():
            champ.disabled = True
    if request.method == "POST":
        if not editable:
            messages.error(request, "La fiche n'est plus modifiable.")
        elif form.is_valid():
            cand = form.save()
            if "soumettre" in request.POST:
                cand.statut = Candidature.Statut.SOUMISE
                cand.save(update_fields=["statut"])
                messages.success(request, "Fiche soumise à l'administrateur.")
            else:
                messages.success(request, "Fiche enregistrée.")
            return redirect("ma_fiche")
    return render(request, "campagnes/fiche.html", {"form": form, "cand": cand, "editable": editable})


@role_required("directeur")
def mon_programme(request):
    election = election_courante()
    cand = Candidature.objects.filter(directeur=request.user, election=election).first() if election else None
    if cand is None:
        return render(request, "message.html", {
            "titre": "Aucune liste", "texte": "Aucune liste n'est rattachée à votre compte pour cette élection."})
    prog, _ = Programme.objects.get_or_create(candidature=cand)
    editable = prog.modifiable()
    form = ProgrammeForm(request.POST or None, request.FILES or None, instance=prog)
    if request.method == "POST":
        if not editable:
            messages.error(request, "Le programme n'est plus modifiable.")
        elif form.is_valid():
            prog = form.save(commit=False)
            if "soumettre" in request.POST:
                if not (prog.resume.strip() and prog.axes.strip()):
                    messages.error(request, "Renseignez le résumé et les axes avant de soumettre.")
                    return render(request, "campagnes/programme.html",
                                  {"form": form, "prog": prog, "cand": cand, "editable": editable})
                prog.statut_validation = Programme.Validation.EN_ATTENTE
                messages.success(request, "Programme soumis à validation.")
            else:
                messages.success(request, "Brouillon enregistré.")
            prog.save()
            return redirect("mon_programme")
    return render(request, "campagnes/programme.html",
                  {"form": form, "prog": prog, "cand": cand, "editable": editable})
