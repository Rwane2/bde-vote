from django.contrib import admin, messages

from elections.models import Election

from .models import Candidature, Programme


def _verrouille(election):
    return election.statut != Election.Statut.PREPARATION


def _changer(modeladmin, request, queryset, champ, valeur):
    """Applique la décision et l'inscrit dans le journal d'administration."""
    objets = list(queryset)
    queryset.model.objects.filter(pk__in=[o.pk for o in objets]).update(**{champ: valeur})
    for o in objets:
        modeladmin.log_change(request, o, f"Décision : {valeur.label}")
    return len(objets)


class ProgrammeInline(admin.StackedInline):
    model = Programme
    max_num = 1
    extra = 0

    def has_change_permission(self, request, obj=None):
        return obj is None or not _verrouille(obj.election)

    def has_add_permission(self, request, obj=None):
        return obj is None or not _verrouille(obj.election)


@admin.action(description="Valider les candidatures")
def valider_candidatures(modeladmin, request, queryset):
    en_preparation = queryset.filter(election__statut=Election.Statut.PREPARATION)
    # Une fiche que le directeur peut encore modifier ne se valide pas : elle changerait après lecture.
    en_cours = en_preparation.filter(statut__in=(Candidature.Statut.BROUILLON, Candidature.Statut.A_CORRIGER))
    for cand in en_cours:
        messages.warning(request, f"« {cand} » n'a pas encore été soumise par son directeur : non validée.")
    n = _changer(modeladmin, request, en_preparation.exclude(pk__in=[c.pk for c in en_cours]),
                 "statut", Candidature.Statut.VALIDEE)
    messages.success(request, f"{n} candidature(s) validée(s).")


@admin.action(description="Refuser les candidatures")
def refuser_candidatures(modeladmin, request, queryset):
    n = _changer(modeladmin, request, queryset.filter(election__statut=Election.Statut.PREPARATION),
                 "statut", Candidature.Statut.REFUSEE)
    messages.success(request, f"{n} candidature(s) refusée(s).")


@admin.action(description="Renvoyer au directeur pour correction (renseigner le commentaire avant)")
def renvoyer_candidatures(modeladmin, request, queryset):
    n = _changer(modeladmin, request, queryset.filter(election__statut=Election.Statut.PREPARATION),
                 "statut", Candidature.Statut.A_CORRIGER)
    messages.success(request, f"{n} candidature(s) renvoyée(s) pour correction.")


@admin.register(Candidature)
class CandidatureAdmin(admin.ModelAdmin):
    list_display = ("nom_liste", "election", "directeur", "statut")
    list_filter = ("election", "statut")
    search_fields = ("nom_liste", "directeur__last_name", "directeur__matricule")
    actions = [valider_candidatures, renvoyer_candidatures, refuser_candidatures]
    inlines = [ProgrammeInline]

    # Dès l'ouverture du vote, une liste ne peut plus être renommée, retirée ni supprimée.
    def has_change_permission(self, request, obj=None):
        return obj is None or not _verrouille(obj.election)

    has_delete_permission = has_change_permission

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "election":
            kwargs["queryset"] = Election.objects.filter(statut=Election.Statut.PREPARATION)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Chaque liste a toujours un programme (vide au départ)
        Programme.objects.get_or_create(candidature=form.instance)


@admin.action(description="Valider les programmes")
def valider_programmes(modeladmin, request, queryset):
    en_preparation = queryset.filter(candidature__election__statut=Election.Statut.PREPARATION)
    en_cours = en_preparation.filter(
        statut_validation__in=(Programme.Validation.EN_REDACTION, Programme.Validation.A_CORRIGER))
    for prog in en_cours:
        messages.warning(request, f"« {prog} » n'a pas encore été soumis par son directeur : non validé.")
    n = _changer(modeladmin, request, en_preparation.exclude(pk__in=[p.pk for p in en_cours]),
                 "statut_validation", Programme.Validation.VALIDE)
    messages.success(request, f"{n} programme(s) validé(s).")


@admin.action(description="Demander une correction (renseigner le commentaire avant)")
def demander_correction(modeladmin, request, queryset):
    n = _changer(modeladmin, request, queryset.filter(candidature__election__statut=Election.Statut.PREPARATION),
                 "statut_validation", Programme.Validation.A_CORRIGER)
    messages.success(request, f"{n} programme(s) renvoyé(s) pour correction.")


@admin.register(Programme)
class ProgrammeAdmin(admin.ModelAdmin):
    list_display = ("candidature", "statut_validation")
    list_filter = ("statut_validation", "candidature__election")
    actions = [valider_programmes, demander_correction]

    def has_change_permission(self, request, obj=None):
        return obj is None or not _verrouille(obj.candidature.election)

    has_delete_permission = has_change_permission

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "candidature":
            kwargs["queryset"] = Candidature.objects.filter(
                election__statut=Election.Statut.PREPARATION)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
