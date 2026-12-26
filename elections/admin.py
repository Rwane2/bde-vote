from django.contrib import admin, messages
from django.utils import timezone

from campagnes.models import Candidature, Programme

from .models import Election, InscriptionElectorale


def _changer_statut(modeladmin, request, queryset, avant, apres):
    """Change le statut et l'inscrit dans le journal d'administration."""
    n = 0
    for e in queryset.filter(statut=avant):
        if Election.objects.filter(pk=e.pk, statut=avant).update(statut=apres):
            modeladmin.log_change(request, e, f"Statut : {apres.label}")
            n += 1
    return n


@admin.action(description="Ouvrir le vote")
def ouvrir_vote(modeladmin, request, queryset):
    for e in queryset:
        if e.statut != Election.Statut.PREPARATION:
            messages.warning(request, f"« {e} » n'est plus en préparation.")
            continue
        en_cours = Election.objects.filter(statut=Election.Statut.OUVERTE).first()
        if en_cours:  # le site n'affiche qu'une élection : une seconde resterait invisible des électeurs
            messages.error(request, f"« {e} » : un vote est déjà ouvert (« {en_cours} »). Clôturez-le d'abord.")
            continue
        pretes = e.candidatures.filter(
            statut=Candidature.Statut.VALIDEE,
            programme__statut_validation=Programme.Validation.VALIDE).count()
        if pretes < 1:
            messages.error(request, f"« {e} » : aucune liste validée avec un programme validé.")
            continue
        if not e.inscrits.exists():
            messages.error(request, f"« {e} » : la liste électorale est vide.")
            continue
        if e.fin_vote <= timezone.now():
            messages.error(request, f"« {e} » : la date de fin du vote est déjà passée. Modifiez-la d'abord.")
            continue
        e.statut = Election.Statut.OUVERTE
        e.save()
        modeladmin.log_change(request, e, "Vote ouvert")
        messages.success(request, f"Vote ouvert pour « {e} » (programmes désormais verrouillés).")


@admin.action(description="Clôturer le vote")
def cloturer_vote(modeladmin, request, queryset):
    n = _changer_statut(modeladmin, request, queryset, Election.Statut.OUVERTE, Election.Statut.CLOTUREE)
    messages.success(request, f"{n} élection(s) clôturée(s).")


@admin.action(description="Publier les résultats")
def publier_resultats(modeladmin, request, queryset):
    n = _changer_statut(modeladmin, request, queryset, Election.Statut.CLOTUREE, Election.Statut.PUBLIEE)
    messages.success(request, f"Résultats publiés pour {n} élection(s).")


@admin.register(Election)
class ElectionAdmin(admin.ModelAdmin):
    list_display = ("titre", "annee_universitaire", "debut_vote", "fin_vote", "statut")
    list_filter = ("statut", "annee_universitaire")
    actions = [ouvrir_vote, cloturer_vote, publier_resultats]

    def get_actions(self, request):
        # « Supprimer » était voisin de « Ouvrir le vote » : une erreur de clic effaçait l'élection et ses listes.
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions

    def get_readonly_fields(self, request, obj=None):
        # Le statut ne change que par les actions ci-dessus. Une fois le vote ouvert, seule la date
        # de fin reste modifiable ; après la clôture, plus rien ne l'est.
        if obj is None or obj.statut == Election.Statut.PREPARATION:
            return ("statut",)
        champs = [f.name for f in Election._meta.fields if f.editable and not f.primary_key]
        if obj.statut == Election.Statut.OUVERTE:
            champs.remove("fin_vote")
        return champs

    def has_delete_permission(self, request, obj=None):
        return obj is None or obj.statut == Election.Statut.PREPARATION


@admin.register(InscriptionElectorale)
class InscriptionAdmin(admin.ModelAdmin):
    list_display = ("electeur", "election", "a_vote")
    list_filter = ("election", "a_vote")
    search_fields = ("electeur__matricule", "electeur__last_name")
    readonly_fields = ("a_vote",)

    # La liste électorale est figée dès l'ouverture : sinon, supprimer puis réinscrire
    # un électeur lui permettrait de voter deux fois.
    def has_change_permission(self, request, obj=None):
        return obj is None or obj.election.statut == Election.Statut.PREPARATION

    has_delete_permission = has_change_permission

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "election":
            kwargs["queryset"] = Election.objects.filter(statut=Election.Statut.PREPARATION)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
