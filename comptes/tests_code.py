import time
from io import StringIO
from unittest import mock

import pyotp
from django.contrib.admin.models import LogEntry
from django.core.management import CommandError, call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from comptes.models import CodeAdministrateur, EchecConnexion, TentativeConnexion, Utilisateur

MDP = "Bon-Mot-2026"


class CodeAdministrateurTests(TestCase):
    def setUp(self):
        self.admin = Utilisateur.objects.create_superuser("adm", "a@t.sn", MDP, matricule="A1")
        self.etudiant = Utilisateur.objects.create_user("E1", email="e@t.sn", matricule="E1", password=MDP)
        self.decalage = 0

    def code(self):
        """Chaque appel donne le code de la période suivante, comme si 30 secondes étaient passées."""
        self.decalage += 1
        self.horloge = time.time() + 30 * self.decalage
        p = mock.patch("comptes.double_facteur.time.time", return_value=self.horloge)
        p.start()
        self.addCleanup(p.stop)
        return pyotp.TOTP(CodeAdministrateur.objects.get(user=self.admin).secret).at(int(self.horloge))

    def activer(self):
        self.client.force_login(self.admin)
        self.client.get(reverse("activer_code"))
        r = self.client.post(reverse("activer_code"), {"code": self.code()})
        self.assertEqual(r.status_code, 200)
        return r.context["codes"]

    def connecter(self):
        c = Client()
        c.post(reverse("login"), {"username": "adm", "password": MDP})
        return c

    def test_mot_de_passe_seul_ne_suffit_plus(self):
        self.activer()
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
        c = self.connecter()
        for nom in ("accueil", "admin:index", "import_etudiants", "changer_mdp", "activer_code", "compte"):
            self.assertRedirects(c.get(reverse(nom)), f"{reverse('demander_code')}?next={reverse(nom).replace('/', '%2F')}")
        self.assertRedirects(c.post(reverse("import_etudiants"), {}), reverse("demander_code"))
        r = c.post(reverse("demander_code"), {"code": self.code(), "next": reverse("import_etudiants")})
        self.assertRedirects(r, reverse("import_etudiants"))

    def test_code_a_usage_unique(self):
        self.activer()
        code = self.code()
        self.assertEqual(self.connecter().post(reverse("demander_code"), {"code": code}).status_code, 302)
        self.assertEqual(self.connecter().post(reverse("demander_code"), {"code": code}).status_code, 200)

    def test_codes_de_secours(self):
        codes = self.activer()
        self.assertEqual(len(set(codes)), 8)
        enregistre = str(CodeAdministrateur.objects.values_list("secours", flat=True).get())
        self.assertNotIn(codes[0].replace("-", ""), enregistre)
        self.assertEqual(self.connecter().post(reverse("demander_code"), {"code": codes[0].upper()}).status_code, 302)
        self.assertEqual(self.connecter().post(reverse("demander_code"), {"code": codes[0]}).status_code, 200)
        self.assertEqual(self.connecter().post(reverse("demander_code"), {"code": codes[1]}).status_code, 302)

    def test_blocage_apres_5_essais(self):
        self.activer()
        for _ in range(5):
            self.connecter().post(reverse("demander_code"), {"code": "pas-un-code"}, REMOTE_ADDR="10.0.0.7")
        self.assertEqual(self.connecter().post(reverse("demander_code"), {"code": self.code()}).status_code, 200)
        ligne = EchecConnexion.objects.get(adresse="10.0.0.7")
        self.assertEqual((ligne.compte, ligne.nombre, ligne.bloque), (self.admin, 5, True))

    def test_adresse_de_retour_exterieure_refusee(self):
        self.activer()
        r = self.connecter().post(reverse("demander_code"), {"code": self.code(), "next": "https://mechant.example/"})
        self.assertRedirects(r, reverse("accueil"), fetch_redirect_response=False)

    @override_settings(CODE_ADMIN_OBLIGATOIRE=True)
    def test_obligatoire_en_production(self):
        c = self.connecter()
        self.assertRedirects(c.get(reverse("admin:index")), reverse("activer_code"))
        self.assertEqual(c.get(reverse("confidentialite")).status_code, 200)
        self.assertEqual(c.post(reverse("logout")).status_code, 302)
        self.client.force_login(self.etudiant)
        self.assertEqual(self.client.get(reverse("accueil")).status_code, 200)

    @override_settings(CODE_ADMIN_OBLIGATOIRE=True)
    def test_mot_de_passe_provisoire_avant_activation(self):
        Utilisateur.objects.filter(pk=self.admin.pk).update(doit_changer_mdp=True)
        self.assertRedirects(self.connecter().get(reverse("accueil")), reverse("changer_mdp"))

    def test_reserve_aux_administrateurs_et_secret_non_reaffiche(self):
        self.client.force_login(self.etudiant)
        for nom in ("demander_code", "activer_code"):
            self.assertEqual(self.client.get(reverse(nom)).status_code, 403)
        self.activer()
        self.assertRedirects(self.client.get(reverse("activer_code")), reverse("compte"))

    def test_telephone_perdu(self):
        self.activer()
        ancienne = self.client
        autre = Utilisateur.objects.create_user("adm2", email="a2@t.sn", matricule="A2", password=MDP, role="admin")
        c = Client()
        c.force_login(autre)
        c.post(reverse("admin:comptes_utilisateur_changelist"),
               {"action": "effacer_code", "_selected_action": [self.admin.pk]})
        self.assertFalse(CodeAdministrateur.objects.exists())
        self.assertTrue(LogEntry.objects.filter(user=autre, change_message__contains="effacé").exists())
        self.client = Client()
        self.activer()
        self.assertEqual(ancienne.get(reverse("accueil")).status_code, 302)  # l'ancienne session ne vaut plus rien
        call_command("reinitialiser_code", "adm", stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("reinitialiser_code", "adm")
        self.assertFalse(TentativeConnexion.objects.exists())
