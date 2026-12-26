from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from campagnes.models import Candidature, Programme
from comptes.models import Utilisateur
from elections.models import Election, InscriptionElectorale
from elections.utils import election_courante
from vote.models import Bulletin

PREPARATION, OUVERTE, CLOTUREE, PUBLIEE = Election.Statut.values


class ElectionTests(TestCase):
    def setUp(self):
        cree = Utilisateur.objects.create_user
        self.admin = cree("A", email="a@t.sn", matricule="A", password="x", role="admin")
        self.directeur = cree("D", email="d@t.sn", matricule="D", password="x", role="directeur")
        self.etudiant = cree("S", email="s@t.sn", matricule="S", password="x")
        self.e1 = self.election("En cours", 0)
        self.e2 = self.election("Suivante", 30)

    def election(self, titre, jours):
        """Une élection prête à ouvrir, dont le vote commence dans « jours » jours."""
        n = timezone.now() + timedelta(days=jours)
        e = Election.objects.create(
            titre=titre, annee_universitaire="2026-2027", debut_campagne=n - timedelta(days=5),
            fin_campagne=n - timedelta(days=2), debut_vote=n - timedelta(hours=1), fin_vote=n + timedelta(days=1))
        c = Candidature.objects.create(election=e, nom_liste="Liste " + titre, directeur=self.directeur, statut="validee")
        Programme.objects.create(candidature=c, statut_validation="valide")
        InscriptionElectorale.objects.create(election=e, electeur=self.etudiant)
        return e

    def statut(self, e, statut):
        Election.objects.filter(pk=e.pk).update(statut=statut)

    def action(self, nom, *elections):
        self.client.post(reverse("admin:elections_election_changelist"),
                         {"action": nom, "_selected_action": [e.pk for e in elections]})
        return [Election.objects.get(pk=e.pk).statut for e in elections]

    def test_election_affichee(self):
        for s1, s2, attendue in [(PREPARATION, PREPARATION, self.e2), (OUVERTE, PREPARATION, self.e1),
                                 (OUVERTE, CLOTUREE, self.e1), (CLOTUREE, PREPARATION, self.e1),
                                 (PUBLIEE, PREPARATION, self.e2), (PUBLIEE, OUVERTE, self.e2)]:
            self.statut(self.e1, s1)
            self.statut(self.e2, s2)
            self.assertEqual(election_courante(), attendue, (s1, s2))

    def test_nouvelle_election_n_interrompt_pas_le_vote(self):
        self.statut(self.e1, OUVERTE)
        self.election("Creee pendant le vote", 60)
        self.client.force_login(self.etudiant)
        self.assertContains(self.client.get(reverse("voter")), "Liste En cours")
        self.client.post(reverse("voter"), {"choix": self.e1.candidatures.get().pk})
        self.assertEqual(Bulletin.objects.get().election, self.e1)

    def test_pas_de_suppression_depuis_le_menu(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("admin:elections_election_changelist"))
        self.assertContains(page, 'value="ouvrir_vote"')
        self.assertNotContains(page, 'value="delete_selected"')
        self.client.post(reverse("admin:elections_election_changelist"),
                         {"action": "delete_selected", "_selected_action": [self.e1.pk], "post": "yes"})
        self.assertTrue(Election.objects.filter(pk=self.e1.pk).exists())

    def test_un_seul_vote_ouvert_a_la_fois(self):
        self.client.force_login(self.admin)
        self.assertEqual(sorted(self.action("ouvrir_vote", self.e1, self.e2)), sorted([OUVERTE, PREPARATION]))
        self.assertEqual(sorted(self.action("ouvrir_vote", self.e1, self.e2)), sorted([OUVERTE, PREPARATION]))
        self.action("cloturer_vote", self.e1, self.e2)
        self.action("ouvrir_vote", self.e1, self.e2)
        self.assertEqual(sorted(e.statut for e in Election.objects.all()), sorted([CLOTUREE, OUVERTE]))

    def test_seul_l_administrateur_gere_le_scrutin(self):
        url = reverse("admin:elections_election_change", args=[self.e1.pk])
        fin = timezone.localtime(self.e1.fin_vote + timedelta(days=3))
        periode = {"fin_vote_0": fin.strftime("%d/%m/%Y"), "fin_vote_1": "12:00:00"}
        for user in (None, self.etudiant, self.directeur):
            self.client.logout()
            if user:
                self.client.force_login(user)
            self.statut(self.e1, PREPARATION)
            self.assertEqual(self.action("ouvrir_vote", self.e1), [PREPARATION])
            self.statut(self.e1, OUVERTE)
            self.assertEqual(self.action("cloturer_vote", self.e1), [OUVERTE])
            self.assertEqual(self.client.post(url, periode).status_code, 302)
            self.statut(self.e1, CLOTUREE)
            self.assertEqual(self.action("publier_resultats", self.e1), [CLOTUREE])
            self.client.post(reverse("admin:elections_election_add"), {"titre": "Pirate"})
            self.assertEqual(Election.objects.count(), 2)
            self.assertEqual(Election.objects.get(pk=self.e1.pk).fin_vote, self.e1.fin_vote)
        self.client.force_login(self.admin)
        self.statut(self.e1, PREPARATION)
        self.assertEqual(self.action("ouvrir_vote", self.e1), [OUVERTE])
        self.client.post(url, periode)
        self.assertEqual(timezone.localtime(Election.objects.get(pk=self.e1.pk).fin_vote).date(), fin.date())
        self.assertEqual(self.action("cloturer_vote", self.e1), [CLOTUREE])

    def test_resultats_publies_restent_visibles_pendant_la_preparation_suivante(self):
        self.client.force_login(self.etudiant)
        page = reverse("resultats")
        self.statut(self.e1, PUBLIEE)
        self.assertContains(self.client.get(page), "Liste En cours")
        self.statut(self.e2, OUVERTE)
        self.assertContains(self.client.get(page), "Aucun résultat")
        self.statut(self.e2, CLOTUREE)
        self.assertContains(self.client.get(page), "Aucun résultat")
