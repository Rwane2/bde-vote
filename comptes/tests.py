from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.admin.models import LogEntry
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from comptes.demo import COMPTES, MOTS_DE_PASSE_PUBLICS, comptes_ouverts, refuser_en_production
from comptes.importer import importer_etudiants
from comptes.models import EchecConnexion, TentativeConnexion, Utilisateur
from comptes.securite import cellule_csv
from elections.models import Election


class ConnexionTests(TestCase):
    def setUp(self):
        self.u = Utilisateur.objects.create_user("E1", email="e1@t.sn", matricule="E1", password="Bon-Mot-2026")
        self.admin = Utilisateur.objects.create_superuser("adm", "a@t.sn", "Bon-Mot-2026", matricule="A1")

    def essayer(self, mdp, url="login", user="E1", **extra):
        return self.client.post(reverse(url), {"username": user, "password": mdp}, **extra)

    def test_connexion_normale(self):
        self.assertRedirects(self.essayer("Bon-Mot-2026"), reverse("accueil"))
        self.assertEqual(TentativeConnexion.objects.count(), 0)

    def test_blocage_apres_5_echecs_puis_deblocage(self):
        for _ in range(5):
            self.essayer("faux")
        self.assertEqual(self.essayer("Bon-Mot-2026").status_code, 200)  # bloqué malgré le bon mot de passe
        TentativeConnexion.objects.update(debut=timezone.now() - timedelta(minutes=16))
        self.assertEqual(self.essayer("Bon-Mot-2026").status_code, 302)

    def test_blocage_aussi_sur_admin(self):
        for _ in range(5):
            self.essayer("faux", "admin:login", "adm")
        self.assertEqual(self.essayer("Bon-Mot-2026", "admin:login", "adm").status_code, 200)

    def test_un_tiers_ne_bloque_pas_le_compte(self):
        for _ in range(6):
            self.essayer("faux", REMOTE_ADDR="10.0.0.9")
        self.assertEqual(self.essayer("Bon-Mot-2026").status_code, 302)

    def test_adresse_falsifiee_ignoree(self):
        for i in range(5):
            self.essayer("faux", HTTP_X_FORWARDED_FOR=f"1.1.1.{i}")
        self.assertEqual(self.essayer("Bon-Mot-2026", HTTP_X_FORWARDED_FOR="9.9.9.9").status_code, 200)

    @override_settings(NB_PROXYS=1)
    def test_adresse_falsifiee_ignoree_derriere_proxy(self):
        for i in range(5):
            self.essayer("faux", HTTP_X_FORWARDED_FOR=f"1.1.1.{i}, 5.5.5.5")
        self.assertEqual(self.essayer("Bon-Mot-2026", HTTP_X_FORWARDED_FOR="9.9.9.9, 5.5.5.5").status_code, 200)
        self.assertEqual(self.essayer("Bon-Mot-2026", HTTP_X_FORWARDED_FOR="6.6.6.6").status_code, 302)

    def test_mot_de_passe_provisoire(self):
        Utilisateur.objects.filter(pk=self.u.pk).update(doit_changer_mdp=True)
        self.essayer("Bon-Mot-2026")
        for nom in ("accueil", "voter", "liste_listes"):
            self.assertRedirects(self.client.get(reverse(nom)), reverse("changer_mdp"))
        url = reverse("changer_mdp")
        r = self.client.post(url, {"old_password": "Bon-Mot-2026", "new_password1": "Bon-Mot-2026",
                                   "new_password2": "Bon-Mot-2026"})
        self.assertEqual(r.status_code, 200)  # même mot de passe refusé
        r = self.client.post(url, {"old_password": "Bon-Mot-2026", "new_password1": "Autre-Mot-77",
                                   "new_password2": "Autre-Mot-77"})
        self.assertRedirects(r, reverse("accueil"))
        self.u.refresh_from_db()
        self.assertFalse(self.u.doit_changer_mdp)
        self.assertTrue(self.u.check_password("Autre-Mot-77"))

    def test_reinitialisation_par_admin_rend_provisoire(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("admin:auth_user_password_change", args=[self.u.pk]),
                             {"password1": "Donne-Par-Admin-1", "password2": "Donne-Par-Admin-1",
                              "usable_password": "true"})
        self.assertEqual(r.status_code, 302)
        self.u.refresh_from_db()
        self.assertTrue(self.u.doit_changer_mdp)

    def test_entetes(self):
        r = self.client.get(reverse("accueil"))
        self.assertIn("script-src 'self'", r["Content-Security-Policy"])
        self.assertNotContains(r, "googleapis")
        self.assertNotContains(r, "jsdelivr")

    def test_cellule_csv(self):
        self.assertEqual(cellule_csv("=1+1"), "'=1+1")
        self.assertEqual(cellule_csv("Avenir"), "Avenir")
        self.assertEqual(cellule_csv(12), 12)


class ImportSecuriteTests(TestCase):
    def setUp(self):
        n = timezone.now()
        self.e = Election.objects.create(
            titre="BDE", annee_universitaire="2026-2027", debut_campagne=n, fin_campagne=n + timedelta(days=1),
            debut_vote=n + timedelta(days=2), fin_vote=n + timedelta(days=3))

    def importer(self, octets):
        return importer_etudiants(SimpleUploadedFile("e.csv", octets), self.e)

    def test_mot_de_passe_provisoire_et_lignes_invalides(self):
        r = self.importer("matricule;nom;email\nE1;Diop;a@t.sn\nE2;Fall;pas-un-email\nE3;Ba;A@T.SN\n".encode())
        self.assertEqual([c["matricule"] for c in r["crees"]], ["E1"])
        self.assertEqual(len(r["erreurs"]), 2)
        u = Utilisateur.objects.get(matricule="E1")
        self.assertTrue(u.doit_changer_mdp)
        self.assertTrue(u.check_password(r["crees"][0]["mdp"]))

    def test_csv_mal_encode(self):
        with self.assertRaisesMessage(ValueError, "UTF-8"):
            self.importer("matricule;nom;email\nE1;Né;a@t.sn\n".encode("latin-1"))


class ComptesDemoTests(TestCase):
    def setUp(self):
        self.u = Utilisateur.objects.create_user("ETU001", email="e@t.sn", matricule="ETU001",
                                                 password=COMPTES["ETU001"])

    def connexion(self, mdp):
        return self.client.post(reverse("login"), {"username": "ETU001", "password": mdp}).status_code

    # Les tests tournent avec DEBUG=False, comme un vrai serveur
    def test_production_refuse_de_demarrer_puis_accepte(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "ETU001"):
            refuser_en_production()
        self.u.set_password("Un-Vrai-Secret-99")
        self.u.save()
        refuser_en_production()

    def test_compte_desactive_ignore(self):
        Utilisateur.objects.update(is_active=False)
        self.assertEqual(comptes_ouverts(), [])

    def test_connexion_refusee_en_production(self):
        self.assertEqual(self.connexion(COMPTES["ETU001"]), 200)

    @override_settings(DEBUG=True)
    def test_developpement_inchange(self):
        refuser_en_production()
        self.assertEqual(self.connexion(COMPTES["ETU001"]), 302)


class ChoixMotDePassePublicTests(TestCase):
    """Un mot de passe de démonstration est refusé partout où l'on peut en choisir un."""
    ANCIEN, BON = "Un-Vrai-Secret-99", "Girafe-Bleue-77"

    def setUp(self):
        self.chef = Utilisateur.objects.create_superuser("chef", "c@t.sn", self.ANCIEN, matricule="C1")
        self.etu = Utilisateur.objects.create_user("E1", email="e@t.sn", matricule="E1", password=self.ANCIEN)

    def verifier(self, user, envoyer):
        for mdp in sorted(MOTS_DE_PASSE_PUBLICS):
            with self.subTest(mdp=mdp):
                self.assertContains(envoyer(mdp), "Ce mot de passe est public")
                user.refresh_from_db()
                self.assertTrue(user.check_password(self.ANCIEN))
        self.assertEqual(envoyer(self.BON).status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password(self.BON))

    def test_mon_compte(self):
        self.client.force_login(self.etu)
        self.verifier(self.etu, lambda mdp: self.client.post(
            reverse("changer_mdp"), {"old_password": self.ANCIEN, "new_password1": mdp, "new_password2": mdp}))

    def test_reinitialisation_par_un_administrateur(self):
        self.client.force_login(self.chef)
        url = reverse("admin:auth_user_password_change", args=[self.etu.pk])
        self.verifier(self.etu, lambda mdp: self.client.post(
            url, {"password1": mdp, "password2": mdp, "usable_password": "true"}))

    def test_creation_par_un_administrateur(self):
        self.client.force_login(self.chef)
        for mdp in sorted(MOTS_DE_PASSE_PUBLICS):
            r = self.client.post(reverse("admin:comptes_utilisateur_add"), {
                "username": "N1", "email": "n@t.sn", "matricule": "N1", "role": "etudiant",
                "password1": mdp, "password2": mdp})
            self.assertContains(r, "Ce mot de passe est public")
        self.assertFalse(Utilisateur.objects.filter(username="N1").exists())

    def test_commande_changepassword(self):
        chemin = "django.contrib.auth.management.commands.changepassword.getpass.getpass"
        with mock.patch(chemin, return_value=sorted(MOTS_DE_PASSE_PUBLICS)[0]):
            with self.assertRaises(CommandError):
                call_command("changepassword", "chef", stdout=StringIO(), stderr=StringIO())
        self.chef.refresh_from_db()
        self.assertTrue(self.chef.check_password(self.ANCIEN))


@override_settings(DEBUG=True)  # le cas dangereux : réglage de production oublié sur le vrai serveur
class SeedDemoTests(TestCase):
    def seed(self):
        call_command("seed_demo", stdout=StringIO())

    def etat(self):
        return list(Utilisateur.objects.order_by("pk").values()), Election.objects.count()

    def verifier_refus(self):
        avant = self.etat()
        with self.assertRaises(CommandError):
            self.seed()
        self.assertEqual(self.etat(), avant)

    def test_base_vide_puis_relance_sans_modification(self):
        self.seed()
        self.assertEqual(comptes_ouverts(), sorted(COMPTES))
        avant = self.etat()
        self.seed()
        self.assertEqual(self.etat(), avant)

    def test_refus_si_vrai_admin_nomme_admin(self):
        Utilisateur.objects.create_superuser("admin", "vrai@t.sn", "Un-Vrai-Secret-99", matricule="ADM001")
        self.verifier_refus()

    def test_refus_si_autres_comptes(self):
        Utilisateur.objects.create_user("2026-001", email="x@t.sn", matricule="2026-001", password="x")
        self.verifier_refus()

    def test_refus_si_un_compte_demo_a_change_de_mot_de_passe(self):
        self.seed()
        u = Utilisateur.objects.get(username="ETU001")
        u.set_password("Un-Vrai-Secret-99")
        u.save()
        self.verifier_refus()


class RoleTests(TestCase):
    def setUp(self):
        self.chef = Utilisateur.objects.create_superuser("chef", "c@t.sn", "x", matricule="C1")
        self.autre = Utilisateur.objects.create_user("autre", email="o@t.sn", matricule="O1", password="x", role="admin")
        self.client.force_login(self.chef)

    def modifier(self, user, **donnees):
        base = {"username": user.username, "matricule": user.matricule, "email": user.email,
                "role": user.role, "is_active": "on"}
        r = self.client.post(reverse("admin:comptes_utilisateur_change", args=[user.pk]), {**base, **donnees})
        self.assertEqual(r.status_code, 302)
        user.refresh_from_db()
        return user.role, user.is_staff, user.is_superuser

    def test_creation(self):
        for u in (self.chef, self.autre):
            self.assertEqual((u.role, u.is_staff, u.is_superuser), ("admin", True, True))

    def test_changer_le_role_retire_tous_les_droits_aussitot(self):
        session = Client()
        session.force_login(self.autre)
        self.assertEqual(session.get(reverse("admin:index")).status_code, 200)
        for role in ("etudiant", "directeur"):
            self.assertEqual(self.modifier(self.autre, role="admin"), ("admin", True, True))
            self.assertEqual(self.modifier(self.autre, role=role), (role, False, False))
            self.assertEqual(session.get(reverse("admin:index")).status_code, 302)
            self.assertEqual(session.get(reverse("import_etudiants")).status_code, 403)

    def test_droits_impossibles_sans_le_role(self):
        self.assertEqual(self.modifier(self.autre, role="etudiant", is_staff="on", is_superuser="on"),
                         ("etudiant", False, False))

    def test_ne_peut_pas_se_retirer_soi_meme(self):
        self.assertEqual(self.modifier(self.chef, role="etudiant", is_active=""), ("admin", True, True))
        self.assertTrue(self.chef.is_active)

    def test_enregistrement_partiel(self):
        self.autre.role = "etudiant"
        self.autre.save(update_fields=["role"])
        self.autre.refresh_from_db()
        self.assertEqual((self.autre.is_staff, self.autre.is_superuser), (False, False))


class JournalImportTests(TestCase):
    CSV = "matricule;nom;email\nN1;Diop;n1@t.sn\nANCIEN;Ba;anc@t.sn\n;Sans;x@t.sn\n".encode()

    def setUp(self):
        ImportSecuriteTests.setUp(self)
        self.admin = Utilisateur.objects.create_superuser("adm", "a@t.sn", "x", matricule="A1")
        Utilisateur.objects.create_user("ANCIEN", email="anc@t.sn", matricule="ANCIEN", password="x")
        self.client.force_login(self.admin)

    def importer(self, contenu=None, nom="liste.csv"):
        return self.client.post(reverse("import_etudiants"), {
            "election": self.e.pk, "fichier": SimpleUploadedFile(nom, contenu or self.CSV)})

    def test_import_inscrit_au_journal_sans_mot_de_passe(self):
        rapport = self.importer().context["rapport"]
        ligne = LogEntry.objects.get()
        self.assertEqual((ligne.user, ligne.object_id), (self.admin, str(self.e.pk)))
        for texte in ("liste.csv", "1 compte(s) créé(s)", "2 électeur(s) ajouté(s)", "1 ligne(s) ignorée(s)",
                      "Comptes créés et inscrits : N1.", "Comptes existants inscrits : ANCIEN."):
            self.assertIn(texte, ligne.change_message)
        self.assertNotIn(rapport["crees"][0]["mdp"], ligne.change_message)
        self.importer()  # même un import sans nouveauté laisse une trace
        self.assertEqual(LogEntry.objects.count(), 2)

    def test_affichage_du_journal(self):
        self.importer()
        r = self.client.get(reverse("admin:admin_logentry_changelist"), {"q": "ANCIEN"})
        self.assertContains(r, "Import d&#x27;électeurs")
        r = self.client.get(reverse("admin:admin_logentry_change", args=[LogEntry.objects.get().pk]))
        self.assertContains(r, "Comptes existants inscrits : ANCIEN.")

    def test_fichier_refuse_ne_change_rien(self):
        self.importer(b"colonne;fausse\n1;2\n")
        self.assertEqual((LogEntry.objects.count(), self.e.inscrits.count()), (0, 0))

    def test_pas_d_import_sans_journal(self):
        avant = Utilisateur.objects.count()
        with mock.patch("comptes.importer.LogEntry.objects.create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.importer()
        self.assertEqual((Utilisateur.objects.count(), self.e.inscrits.count()), (avant, 0))


class EchecsVisiblesTests(TestCase):
    def setUp(self):
        ConnexionTests.setUp(self)

    def essayer(self, user, mdp="faux", n=1, **extra):
        for _ in range(n):
            self.client.post(reverse("login"), {"username": user, "password": mdp}, **extra)

    def test_echecs_regroupes_puis_blocage(self):
        self.essayer("E1", n=4)
        ligne = EchecConnexion.objects.get()
        self.assertEqual((ligne.compte, ligne.nombre, ligne.bloque, ligne.adresse), (self.u, 4, False, "127.0.0.1"))
        self.essayer("E1", n=3)
        ligne.refresh_from_db()
        self.assertEqual((ligne.nombre, ligne.bloque), (7, True))
        self.essayer("E1", REMOTE_ADDR="10.0.0.9")
        self.assertEqual(EchecConnexion.objects.count(), 2)

    def test_connexion_reussie_non_notee(self):
        self.essayer("E1", "Bon-Mot-2026")
        self.assertEqual(EchecConnexion.objects.count(), 0)

    def test_texte_saisi_jamais_enregistre(self):
        self.essayer("MonSecretTapeIci", "AutreSecret")
        contenu = str(list(EchecConnexion.objects.values())) + str(list(TentativeConnexion.objects.values()))
        self.assertNotIn("Secret", contenu)
        self.assertIsNone(EchecConnexion.objects.get().compte)

    def test_visible_par_l_admin_seulement_et_non_modifiable(self):
        self.essayer("adm", n=5)
        liste = reverse("admin:comptes_echecconnexion_changelist")
        self.client.force_login(self.u)
        self.assertEqual(self.client.get(liste).status_code, 302)
        self.assertNotContains(self.client.get(reverse("accueil")), "Connexions ratées")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(liste), "127.0.0.1")
        self.assertContains(self.client.get(reverse("accueil")), "un compte administrateur a été bloqué")
        pk = EchecConnexion.objects.get().pk
        for action in ("change", "delete"):
            url = reverse(f"admin:comptes_echecconnexion_{action}", args=[pk])
            self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 403)

    def test_effacement_apres_30_jours_et_compte_supprimable(self):
        self.essayer("E1")
        self.client.force_login(self.admin)
        self.client.post(reverse("admin:comptes_utilisateur_delete", args=[self.u.pk]), {"post": "yes"})
        self.assertFalse(Utilisateur.objects.filter(username="E1").exists())
        EchecConnexion.objects.update(dernier=timezone.now() - timedelta(days=31))
        self.client.get(reverse("admin:comptes_echecconnexion_changelist"))
        self.assertEqual(EchecConnexion.objects.count(), 0)
