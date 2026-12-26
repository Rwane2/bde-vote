from datetime import timedelta

from django.contrib.admin.models import LogEntry
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from campagnes.models import Candidature
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale
from vote.models import Bulletin
from vote.services import VoteError, enregistrer_vote

from . import tests as base


class ScrutinSecuriteTests(TestCase):
    def setUp(self):
        base.VoteTests.setUp(self)
        self.admin = Utilisateur.objects.create_superuser("adm", "a@t.sn", "x", matricule="A1")
        self.client.force_login(self.admin)

    def test_ordre_des_bulletins_absent(self):
        if connection.vendor != "sqlite":
            self.skipTest("propre à SQLite")
        for _ in range(30):
            Bulletin.objects.create(election=self.e, candidature=self.c)
        with connection.cursor() as c:
            c.execute("SELECT sql FROM sqlite_master WHERE name='vote_bulletin'")
            self.assertTrue(c.fetchone()[0].endswith("WITHOUT ROWID"))
            c.execute("SELECT id FROM vote_bulletin NOT INDEXED")
            ids = [r[0] for r in c.fetchall()]
        self.assertEqual(ids, sorted(ids))

    def test_vote_refuse_si_cloture_entre_temps(self):
        ancienne = Election.objects.get(pk=self.e.pk)
        Election.objects.filter(pk=self.e.pk).update(statut="cloturee")
        with self.assertRaises(VoteError):
            enregistrer_vote(self.s1, ancienne, self.c)
        self.assertFalse(InscriptionElectorale.objects.get(electeur=self.s1).a_vote)

    def test_choix_unicode_et_merci_sans_vote(self):
        self.client.force_login(self.s1)
        self.assertEqual(self.client.post(reverse("voter"), {"choix": "²"}).status_code, 200)
        self.assertRedirects(self.client.get(reverse("merci")), reverse("voter"))

    def test_admin_ne_peut_pas_toucher_au_scrutin_ouvert(self):
        ins = InscriptionElectorale.objects.get(electeur=self.s1)
        for nom, pk in [("campagnes_candidature", self.c.pk), ("elections_inscriptionelectorale", ins.pk),
                        ("elections_election", self.e.pk), ("comptes_utilisateur", self.s1.pk)]:
            self.client.post(reverse(f"admin:{nom}_delete", args=[pk]), {"post": "yes"})
            self.client.post(reverse(f"admin:{nom}_changelist"), {
                "action": "delete_selected", "_selected_action": [pk], "post": "yes"})
        self.assertTrue(Candidature.objects.filter(pk=self.c.pk).exists())
        self.assertTrue(InscriptionElectorale.objects.filter(pk=ins.pk).exists())
        self.assertTrue(Election.objects.filter(pk=self.e.pk).exists())
        self.assertTrue(Utilisateur.objects.filter(pk=self.s1.pk).exists())
        r = self.client.post(reverse("admin:campagnes_candidature_change", args=[self.c.pk]), {"nom_liste": "Horizon"})
        self.assertEqual(r.status_code, 403)
        self.client.post(reverse("admin:elections_inscriptionelectorale_add"),
                         {"election": self.e.pk, "electeur": self.intrus.pk})
        self.assertFalse(InscriptionElectorale.objects.filter(electeur=self.intrus).exists())

    def test_seule_la_date_de_fin_reste_modifiable(self):
        url = reverse("admin:elections_election_change", args=[self.e.pk])
        fin = timezone.localtime(self.e.fin_vote + timedelta(days=1))
        self.client.post(url, {"titre": "Triche", "fin_vote_0": fin.strftime("%d/%m/%Y"), "fin_vote_1": "12:00:00"})
        self.e.refresh_from_db()
        self.assertEqual(self.e.titre, "BDE")
        self.assertEqual(timezone.localtime(self.e.fin_vote).date(), fin.date())

    def action(self, nom):
        self.client.post(reverse("admin:elections_election_changelist"),
                         {"action": nom, "_selected_action": [self.e.pk]})
        self.e.refresh_from_db()
        return self.e.statut

    def test_actions_journalisees(self):
        self.assertEqual(self.action("cloturer_vote"), "cloturee")
        self.assertEqual(self.action("publier_resultats"), "publiee")
        self.assertEqual(LogEntry.objects.count(), 2)
        self.assertEqual(self.client.get(reverse("admin:admin_logentry_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:admin_logentry_add")).status_code, 403)

    def test_ouverture_refusee_si_date_passee(self):
        Election.objects.filter(pk=self.e.pk).update(statut="preparation", fin_vote=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.action("ouvrir_vote"), "preparation")
        Election.objects.filter(pk=self.e.pk).update(fin_vote=timezone.now() + timedelta(days=1))
        self.assertEqual(self.action("ouvrir_vote"), "ouverte")
