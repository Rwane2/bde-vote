from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from campagnes.models import Candidature, Programme
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale
from vote.models import Bulletin


class VoteTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.e = Election.objects.create(
            titre="BDE", annee_universitaire="2026-2027",
            debut_campagne=now - timedelta(days=5), fin_campagne=now - timedelta(days=2),
            debut_vote=now - timedelta(hours=1), fin_vote=now + timedelta(hours=1),
            statut=Election.Statut.OUVERTE)
        d = Utilisateur.objects.create_user("D1", email="d@t.sn", matricule="D1", password="x", role="directeur")
        self.c = Candidature.objects.create(election=self.e, nom_liste="Avenir", directeur=d, statut="validee")
        Programme.objects.create(candidature=self.c, statut_validation="valide")
        self.s1 = Utilisateur.objects.create_user("S1", email="s1@t.sn", matricule="S1", password="x")
        self.s2 = Utilisateur.objects.create_user("S2", email="s2@t.sn", matricule="S2", password="x")
        self.intrus = Utilisateur.objects.create_user("S3", email="s3@t.sn", matricule="S3", password="x")
        for s in (self.s1, self.s2):
            InscriptionElectorale.objects.create(election=self.e, electeur=s)

    def voter(self, user, choix):
        self.client.force_login(user)
        return self.client.post(reverse("voter"), {"choix": choix})

    def test_vote_ok_et_marque_a_vote(self):
        r = self.voter(self.s1, self.c.pk)
        self.assertRedirects(r, reverse("merci"))
        self.assertEqual(Bulletin.objects.filter(candidature=self.c).count(), 1)
        self.assertTrue(InscriptionElectorale.objects.get(electeur=self.s1).a_vote)

    def test_vote_blanc(self):
        self.voter(self.s1, "blanc")
        self.assertEqual(Bulletin.objects.filter(candidature__isnull=True).count(), 1)

    def test_double_vote_refuse(self):
        self.voter(self.s1, self.c.pk)
        self.voter(self.s1, self.c.pk)
        self.assertEqual(Bulletin.objects.count(), 1)

    def test_non_inscrit_refuse(self):
        r = self.voter(self.intrus, self.c.pk)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_hors_plage_refuse(self):
        self.e.debut_vote = timezone.now() + timedelta(hours=2)
        self.e.fin_vote = timezone.now() + timedelta(hours=3)
        self.e.save()
        self.voter(self.s1, self.c.pk)
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_scrutin_non_ouvert_refuse(self):
        self.e.statut = Election.Statut.PREPARATION
        self.e.save()
        self.voter(self.s1, self.c.pk)
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_choix_invalide(self):
        self.voter(self.s1, "9999")
        self.assertEqual(Bulletin.objects.count(), 0)

    def test_anonymat_bulletin_sans_lien_electeur(self):
        champs = {f.name for f in Bulletin._meta.get_fields()}
        self.assertEqual(champs, {"id", "election", "candidature"})

    def test_resultats_masques_avant_cloture(self):
        self.voter(self.s1, self.c.pk)
        self.client.force_login(self.s2)
        r = self.client.get(reverse("resultats"))
        self.assertContains(r, "Aucun résultat")
        admin = Utilisateur.objects.create_superuser("adm", "a@t.sn", "x", matricule="A1")
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("resultats")), "Aucun résultat")

    def test_resultats_apres_cloture_admin_puis_publication(self):
        self.voter(self.s1, self.c.pk)
        self.e.statut = Election.Statut.CLOTUREE
        self.e.save()
        self.client.force_login(self.s2)
        self.assertContains(self.client.get(reverse("resultats")), "Aucun résultat")
        admin = Utilisateur.objects.create_superuser("adm", "a@t.sn", "x", matricule="A1")
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("resultats")), "Avenir")
        self.e.statut = Election.Statut.PUBLIEE
        self.e.save()
        self.client.force_login(self.s2)
        self.assertContains(self.client.get(reverse("resultats")), "Avenir")

    def test_programme_verrouille_apres_ouverture(self):
        from django.core.exceptions import ValidationError
        p = self.c.programme
        p.resume = "modif"
        with self.assertRaises(ValidationError):
            p.save()
