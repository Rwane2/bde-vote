from django import forms
from django.contrib.auth.forms import PasswordChangeForm

from elections.models import Election

IMPORT_MAX = 2 * 1024 * 1024


class ImportEtudiantsForm(forms.Form):
    election = forms.ModelChoiceField(
        queryset=Election.objects.filter(statut=Election.Statut.PREPARATION),
        label="Élection (en préparation)",
    )
    fichier = forms.FileField(
        label="Fichier CSV ou Excel",
        help_text="Colonnes attendues : matricule, nom, prenom, email, filiere",
    )

    def clean_fichier(self):
        fichier = self.cleaned_data["fichier"]
        if fichier.size > IMPORT_MAX:
            raise forms.ValidationError("Le fichier dépasse 2 Mo.")
        return fichier


class ChangerMotDePasseForm(PasswordChangeForm):
    def clean_new_password1(self):
        nouveau = self.cleaned_data.get("new_password1")
        if nouveau and self.user.check_password(nouveau):
            raise forms.ValidationError("Choisissez un mot de passe différent de l'actuel.")
        return nouveau

    def save(self, commit=True):
        self.user.doit_changer_mdp = False
        return super().save(commit)
