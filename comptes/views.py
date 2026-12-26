import csv
import io
from datetime import timedelta
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordChangeView
from django.db.models import Count, Q, Sum
from django.shortcuts import render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.cache import never_cache

from campagnes.models import Candidature, Programme
from elections.models import InscriptionElectorale
from elections.utils import election_courante

from .decorators import role_required
from .forms import ChangerMotDePasseForm, ImportEtudiantsForm
from .importer import importer_et_journaliser
from .models import CodeAdministrateur, EchecConnexion
from .securite import cellule_csv


def accueil(request):
    """Page publique pour les visiteurs, tableau de bord pour les utilisateurs connectés."""
    if not request.user.is_authenticated:
        return render(request, "landing.html")
    election = election_courante()
    inscription = None
    if election and request.user.role == "etudiant":
        inscription = InscriptionElectorale.objects.filter(
            election=election, electeur=request.user).first()
    etapes = []
    if election:
        ordre = ["preparation", "ouverte", "cloturee", "publiee"]
        libelles = ["Préparation", "Vote", "Dépouillement", "Résultats"]
        courant = ordre.index(election.statut)
        for i, libelle in enumerate(libelles):
            if election.statut == "publiee" or i < courant:
                etat = "done"
            elif i == courant:
                etat = "current"
            else:
                etat = "todo"
            etapes.append({"label": libelle, "etat": etat})
    stats = None
    if election and request.user.role == "admin":
        inscrits = election.inscrits.count()
        votants = election.inscrits.filter(a_vote=True).count()
        stats = {
            "inscrits": inscrits, "votants": votants,
            "taux": round(100 * votants / inscrits, 1) if inscrits else 0,
            "listes_total": election.candidatures.count(),
            "listes_validees": election.candidatures.filter(statut=Candidature.Statut.VALIDEE).count(),
            "programmes_valides": Programme.objects.filter(
                candidature__election=election, statut_validation=Programme.Validation.VALIDE).count(),
        }
    elif election and request.user.role == "directeur":
        stats = {"cand": Candidature.objects.filter(directeur=request.user, election=election).first()}
    echecs = None
    if request.user.role == "admin":
        echecs = EchecConnexion.objects.filter(dernier__gte=timezone.now() - timedelta(hours=24)).aggregate(
            essais=Sum("nombre", default=0), blocages=Count("pk", filter=Q(bloque=True)),
            admins=Count("pk", filter=Q(compte__role="admin", bloque=True)))
    listes = (election.candidatures.filter(statut=Candidature.Statut.VALIDEE)
              if election else [])
    return render(request, "accueil.html", {
        "election": election, "inscription": inscription, "etapes": etapes,
        "stats": stats, "listes": listes, "echecs": echecs})


@login_required
def compte(request):
    code = CodeAdministrateur.objects.filter(user=request.user, confirme=True).first()
    return render(request, "comptes/compte.html", {
        "code_actif": code is not None, "codes_restants": len(code.secours) if code else 0})


def confidentialite(request):
    return render(request, "confidentialite.html")


class ChangerMotDePasse(PasswordChangeView):
    form_class = ChangerMotDePasseForm
    template_name = "comptes/mot_de_passe.html"
    success_url = reverse_lazy("accueil")

    def form_valid(self, form):
        messages.success(self.request, "Votre mot de passe est changé.")
        return super().form_valid(form)


@never_cache  # la page affiche les mots de passe provisoires
@role_required("admin")
def import_etudiants(request):
    form = ImportEtudiantsForm(request.POST or None, request.FILES or None)
    rapport = None
    if request.method == "POST" and form.is_valid():
        try:
            rapport = importer_et_journaliser(
                form.cleaned_data["fichier"], form.cleaned_data["election"], request.user)
            tampon = io.StringIO()
            w = csv.writer(tampon, delimiter=";", lineterminator="\n")
            w.writerow(["matricule", "nom", "mot_de_passe"])
            w.writerows([cellule_csv(c["matricule"]), cellule_csv(c["nom"]), c["mdp"]] for c in rapport["crees"])
            rapport["csv_uri"] = "data:text/csv;charset=utf-8," + quote("\ufeff" + tampon.getvalue())
        except ValueError as exc:
            form.add_error("fichier", str(exc))
    return render(request, "comptes/import.html", {"form": form, "rapport": rapport})
