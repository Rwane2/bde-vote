from datetime import timedelta

from django.contrib.admin.models import LogEntry
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from comptes.models import EchecConnexion, Utilisateur
from elections.models import Election, InscriptionElectorale


class DonneesPersonnellesTests(TestCase):
    def setUp(self):
        n = timezone.now()
        self.e = Election.objects.create(
            titre="BDE", annee_universitaire="2026-2027", debut_campagne=n, fin_campagne=n + timedelta(days=1),
            debut_vote=n + timedelta(days=2), fin_vote=n + timedelta(days=3))
        cree = Utilisateur.objects.create_user
        self.admin = cree("A", email="a@t.sn", matricule="A", password="x", role="admin")
        self.awa = cree("MAT77", email="awa@t.sn", matricule="MAT77", password="x", first_name="Awa",
                        last_name="Sarr", filiere="IA")
        self.libre = cree("LIBRE", email="l@t.sn", matricule="LIBRE", password="x")
        InscriptionElectorale.objects.create(election=self.e, electeur=self.awa, a_vote=True)
        EchecConnexion.noter("MAT77", "10.0.0.1", bloque=False)

    def statut(self, statut):
        Election.objects.filter(pk=self.e.pk).update(statut=statut)

    def anonymiser(self, **plus):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("admin:comptes_utilisateur_changelist"), {
            "action": "anonymiser", "_selected_action": [self.awa.pk, self.libre.pk, self.admin.pk], **plus})
        self.awa.refresh_from_db()
        return r

    def test_refuse_avant_publication(self):
        for statut in ("preparation", "ouverte", "cloturee"):
            self.statut(statut)
            self.anonymiser(confirmer="1")
            self.assertEqual(self.awa.matricule, "MAT77", statut)

    def test_demande_confirmation_puis_efface(self):
        self.statut("publiee")
        r = self.anonymiser()
        self.assertContains(r, "1 compte(s)")
        self.assertContains(r, "2 compte(s) sélectionné(s) ne sont pas concernés")
        self.assertEqual(self.awa.matricule, "MAT77")
        self.anonymiser(confirmer="1")
        valeurs = " ".join(str(v) for v in Utilisateur.objects.filter(pk=self.awa.pk).values().get().values())
        for texte in ("MAT77", "Awa", "Sarr", "awa@t.sn", "IA"):
            self.assertNotIn(texte, valeurs)
        self.assertFalse(self.awa.is_active or self.awa.has_usable_password())
        self.assertFalse(EchecConnexion.objects.exists())
        self.assertEqual(self.e.inscrits.filter(a_vote=True).count(), 1)  # participation inchangée
        self.assertNotIn("MAT77", " ".join(LogEntry.objects.values_list("object_repr", flat=True)))
        self.libre.refresh_from_db()
        self.assertEqual(self.libre.matricule, "LIBRE")

    def test_page_publique_et_liens(self):
        self.assertContains(self.client.get(reverse("login")), reverse("confidentialite"))
        self.assertContains(self.client.get(reverse("confidentialite")), "Votre vote est secret")

    def test_pages_connectees_jamais_gardees_en_memoire(self):
        self.assertNotIn("no-store", self.client.get(reverse("accueil")).get("Cache-Control", ""))
        self.client.force_login(self.awa)
        for nom in ("accueil", "compte", "voter", "liste_listes"):
            self.assertIn("no-store", self.client.get(reverse(nom))["Cache-Control"], nom)
