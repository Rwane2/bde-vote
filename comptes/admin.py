from django.contrib import admin, messages
from django.contrib.admin.models import LogEntry
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.template.response import TemplateResponse
from django.utils.text import Truncator

from elections.models import Election, InscriptionElectorale

from .models import CodeAdministrateur, EchecConnexion, Utilisateur


class CreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = Utilisateur
        fields = ("username", "email", "matricule", "first_name", "last_name", "filiere", "role")


class ModificationForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = Utilisateur
        fields = "__all__"


@admin.action(description="Effacer le code à 6 chiffres (téléphone perdu)")
def effacer_code(modeladmin, request, queryset):
    n = 0
    for code in CodeAdministrateur.objects.filter(user__in=queryset).select_related("user"):
        modeladmin.log_change(request, code.user, "Code à 6 chiffres effacé.")
        code.delete()
        n += 1
    messages.success(request, f"{n} code(s) effacé(s). La personne devra relier son nouveau téléphone.")


def anonymisables(queryset):
    """Étudiants dont toutes les élections sont publiées, pas encore anonymisés."""
    inscriptions = InscriptionElectorale.objects.filter(electeur=OuterRef("pk"))
    return (queryset.filter(role=Utilisateur.Role.ETUDIANT)
            .filter(Exists(inscriptions))
            .exclude(Exists(inscriptions.exclude(election__statut=Election.Statut.PUBLIEE)))
            .exclude(email__endswith="@anonyme.invalid"))


@admin.action(description="Effacer l'identité (après publication des résultats)")
def anonymiser(modeladmin, request, queryset):
    total, comptes = queryset.count(), anonymisables(queryset)
    n = comptes.count()
    if not n:
        messages.error(request, "Aucun compte concerné : il faut des étudiants inscrits dont toutes les élections "
                                "ont leurs résultats publiés.")
        return None
    if "confirmer" not in request.POST:  # action définitive : une page demande confirmation
        return TemplateResponse(request, "admin/anonymiser.html", {
            **modeladmin.admin_site.each_context(request), "title": "Effacer l'identité", "opts": modeladmin.model._meta,
            "n": n, "ignores": total - n, "choisis": request.POST.getlist("_selected_action"),
            "tous": request.POST.get("select_across", "0")})
    with transaction.atomic():
        for compte in comptes:
            compte.anonymiser()
            modeladmin.log_change(request, compte, "Identité effacée.")
    messages.success(request, f"Identité effacée pour {n} compte(s).")
    return None


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    form = ModificationForm
    add_form = CreationForm
    fieldsets = (
        (None, {"fields": ("username", "password", "doit_changer_mdp")}),
        ("Identité", {"fields": ("matricule", "first_name", "last_name", "email", "filiere")}),
        ("Rôle et droits", {
            "fields": ("role", "is_active", "is_staff", "is_superuser"),
            "description": "Le rôle décide de tous les droits. Pour retirer un administrateur, changez son rôle. "
                           "Vous ne pouvez ni changer votre propre rôle, ni désactiver votre propre compte."}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": (
            "username", "email", "matricule", "first_name", "last_name",
            "filiere", "role", "password1", "password2")}),
    )
    list_display = ("matricule", "last_name", "first_name", "email", "filiere", "role")
    list_filter = ("role", "filiere")
    search_fields = ("matricule", "last_name", "first_name", "email")
    actions = [effacer_code, anonymiser]

    def get_readonly_fields(self, request, obj=None):
        champs = ["is_staff", "is_superuser", "last_login", "date_joined"]
        if obj is not None and obj.pk == request.user.pk:
            champs += ["role", "is_active"]  # il reste ainsi toujours au moins un administrateur
        return champs

    def save_model(self, request, obj, form, change):
        if not change:
            obj.doit_changer_mdp = True  # le mot de passe a été choisi par un administrateur
        super().save_model(request, obj, form, change)

    def user_change_password(self, request, id, form_url=""):
        reponse = super().user_change_password(request, id, form_url)
        if request.method == "POST" and reponse.status_code == 302 and str(request.user.pk) != str(id):
            Utilisateur.objects.filter(pk=id).update(doit_changer_mdp=True)
        return reponse


@admin.register(LogEntry)
class JournalAdmin(admin.ModelAdmin):
    """Journal des actions d'administration : consultable, jamais modifiable."""
    list_display = ("action_time", "user", "content_type", "object_repr", "action_flag", "detail")
    fields = ("action_time", "user", "content_type", "object_repr", "action_flag", "detail_complet")
    readonly_fields = ("detail_complet",)
    list_filter = ("action_flag", "content_type")
    search_fields = ("object_repr", "user__username", "change_message")
    date_hierarchy = "action_time"

    @admin.display(description="détail")
    def detail(self, obj):
        return Truncator(obj.get_change_message()).chars(160)

    @admin.display(description="détail")
    def detail_complet(self, obj):
        return obj.get_change_message()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EchecConnexion)
class EchecConnexionAdmin(admin.ModelAdmin):
    """Connexions ratées : consultables, jamais modifiables."""
    list_display = ("dernier", "compte_vise", "role", "nombre", "bloque", "adresse")
    list_filter = ("bloque", "compte__role", "dernier")
    search_fields = ("compte__matricule", "compte__last_name", "adresse")
    list_select_related = ("compte",)
    fields = readonly_fields = ("compte_vise", "role", "nombre", "bloque", "adresse", "debut", "dernier")

    @admin.display(description="compte visé", ordering="compte")
    def compte_vise(self, obj):
        return obj.compte or "Identifiant inconnu"

    @admin.display(description="rôle", ordering="compte__role")
    def role(self, obj):
        return obj.compte.get_role_display() if obj.compte else "-"

    def changelist_view(self, request, extra_context=None):
        EchecConnexion.effacer_anciens()
        return super().changelist_view(request, extra_context)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
