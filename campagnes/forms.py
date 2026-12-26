from django import forms

from .models import Candidature, Programme


class CandidatureForm(forms.ModelForm):
    class Meta:
        model = Candidature
        fields = ("nom_liste", "slogan", "logo", "membres")
        widgets = {"membres": forms.Textarea(attrs={"rows": 6})}

    def clean_nom_liste(self):
        nom = self.cleaned_data["nom_liste"]
        if (Candidature.objects.filter(election=self.instance.election, nom_liste__iexact=nom)
                .exclude(pk=self.instance.pk).exists()):
            raise forms.ValidationError("Une autre liste porte déjà ce nom.")
        return nom


class ProgrammeForm(forms.ModelForm):
    class Meta:
        model = Programme
        fields = ("resume", "axes", "document")
        widgets = {"resume": forms.Textarea(attrs={"rows": 5}),
                   "axes": forms.Textarea(attrs={"rows": 6})}

    def clean_document(self):
        doc = self.cleaned_data.get("document")
        if doc and hasattr(doc, "name") and not doc.name.lower().endswith(".pdf"):
            raise forms.ValidationError("Le document doit être un fichier PDF.")
        return doc
