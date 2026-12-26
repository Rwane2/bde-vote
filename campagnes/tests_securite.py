import io
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from campagnes.models import Candidature, Programme
from comptes.models import Utilisateur
from elections.models import Election

DOSSIER = tempfile.mkdtemp()


def image(fmt="PNG", taille=(10, 10)):
    b = io.BytesIO()
    Image.new("RGB", taille).save(b, fmt)
    return b.getvalue()


@override_settings(MEDIA_ROOT=DOSSIER)
class FichiersTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DOSSIER, ignore_errors=True)

    def setUp(self):
        n = timezone.now()
        self.e = Election.objects.create(
            titre="BDE", annee_universitaire="2026-2027", debut_campagne=n, fin_campagne=n + timedelta(days=1),
            debut_vote=n + timedelta(days=2), fin_vote=n + timedelta(days=3))
        cree = Utilisateur.objects.create_user
        self.d = cree("D", email="d@t.sn", matricule="D", password="x", role="directeur")
        self.d2 = cree("D2", email="d2@t.sn", matricule="D2", password="x", role="directeur")
        self.s = cree("S", email="s@t.sn", matricule="S", password="x")
        self.c = Candidature.objects.create(election=self.e, nom_liste="L", directeur=self.d)
        Candidature.objects.create(election=self.e, nom_liste="Autre", directeur=self.d2)
        self.client.force_login(self.d)

    def envoyer_pdf(self, contenu):
        self.client.post(reverse("mon_programme"), {
            "resume": "R", "axes": "A", "document": SimpleUploadedFile("p.pdf", contenu)})
        return Programme.objects.get(candidature=self.c).document

    def envoyer_logo(self, nom, contenu):
        self.client.post(reverse("ma_fiche"), {"nom_liste": "L", "logo": SimpleUploadedFile(nom, contenu)})
        self.c.refresh_from_db()
        return self.c.logo

    def test_faux_pdf_refuse(self):
        self.assertFalse(self.envoyer_pdf(b"<script>alert(1)</script>"))

    def test_logos(self):
        self.assertFalse(self.envoyer_logo("l.gif", image("GIF")))
        self.assertFalse(self.envoyer_logo("l.png", image(taille=(5000, 2))))
        self.assertTrue(self.envoyer_logo("l.png", image()))

    def test_nom_de_liste_deja_pris(self):
        r = self.client.post(reverse("ma_fiche"), {"nom_liste": "autre"})
        self.assertContains(r, "porte déjà ce nom")

    def test_document_prive_jusqu_a_validation(self):
        url = self.envoyer_pdf(b"%PDF-1.4 test").url

        def code(user):
            self.client.logout()
            if user:
                self.client.force_login(user)
            r = self.client.get(url)
            if r.streaming:
                r.close()
            return r.status_code
        self.assertEqual([code(self.d), code(self.d2), code(self.s), code(None)], [200, 404, 404, 302])
        Candidature.objects.filter(pk=self.c.pk).update(statut="validee")
        self.assertEqual(code(self.s), 404)
        Programme.objects.filter(candidature=self.c).update(statut_validation="valide")
        self.assertEqual([code(self.s), code(None)], [200, 302])

    def test_fichier_inconnu(self):
        self.assertEqual(self.client.get("/media/../db.sqlite3").status_code, 404)
        self.assertEqual(self.client.get("/media/logos/x.png").status_code, 404)


class FicheVerrouilleeTests(TestCase):
    def setUp(self):
        FichiersTests.setUp(self)
        self.admin = Utilisateur.objects.create_superuser("adm", "a@t.sn", "x", matricule="A1")

    def envoyer(self, slogan, soumettre=False):
        self.client.force_login(self.d)
        self.client.post(reverse("ma_fiche"), {
            "nom_liste": "L", "slogan": slogan, "membres": "M", **({"soumettre": "1"} if soumettre else {})})
        self.c.refresh_from_db()
        return self.c.slogan, self.c.statut

    def decider(self, action):
        self.client.force_login(self.admin)
        self.client.post(reverse("admin:campagnes_candidature_changelist"),
                         {"action": action, "_selected_action": [self.c.pk]})
        self.c.refresh_from_db()
        return self.c.statut

    def test_parcours_complet(self):
        self.assertEqual(self.envoyer("v1"), ("v1", "brouillon"))
        self.assertEqual(self.envoyer("v2", True), ("v2", "soumise"))
        self.assertEqual(self.envoyer("pirate"), ("v2", "soumise"))
        self.assertEqual(self.envoyer("pirate", True), ("v2", "soumise"))
        self.assertEqual(self.decider("renvoyer_candidatures"), "corriger")
        Candidature.objects.filter(pk=self.c.pk).update(commentaire_admin="Slogan trop long")
        self.client.force_login(self.d)
        self.assertContains(self.client.get(reverse("ma_fiche")), "Slogan trop long")
        self.assertEqual(self.envoyer("v3", True), ("v3", "soumise"))
        self.assertEqual(self.decider("valider_candidatures"), "validee")
        self.assertEqual(self.envoyer("pirate"), ("v3", "validee"))

    def test_brouillon_non_validable_et_refus_verrouille(self):
        self.assertEqual(self.decider("valider_candidatures"), "brouillon")
        self.envoyer("v1", True)
        self.assertEqual(self.decider("refuser_candidatures"), "refusee")
        self.assertEqual(self.envoyer("pirate", True), ("v1", "refusee"))
        self.assertEqual(self.decider("renvoyer_candidatures"), "corriger")
        self.assertEqual(self.envoyer("v2"), ("v2", "corriger"))

    def test_champs_grises_apres_soumission(self):
        self.envoyer("v1", True)
        r = self.client.get(reverse("ma_fiche"))
        self.assertContains(r, "soumise et verrouillée")
        self.assertNotContains(r, 'name="soumettre"')
        self.assertTrue(all(c.field.disabled for c in r.context["form"]))


class ExtensionsEtProgrammesTests(TestCase):
    def test_extensions_controlees_partout(self):
        from django.core.exceptions import ValidationError

        from campagnes.validateurs import valider_logo, valider_pdf
        valider_logo(SimpleUploadedFile("Logo.PNG", image()))
        valider_pdf(SimpleUploadedFile("doc.PDF", b"%PDF-1.4"))
        for controle, nom, contenu in [(valider_logo, "logo.html", image()), (valider_pdf, "doc.html", b"%PDF-1.4"),
                                       (valider_pdf, "doc.pdf.svg", b"%PDF-1.4")]:
            with self.assertRaises(ValidationError, msg=nom):
                controle(SimpleUploadedFile(nom, contenu))

    def test_programme_non_soumis_non_valide(self):
        n = timezone.now()
        e = Election.objects.create(
            titre="BDE", annee_universitaire="2026-2027", debut_campagne=n, fin_campagne=n + timedelta(days=1),
            debut_vote=n + timedelta(days=2), fin_vote=n + timedelta(days=3))
        cree = Utilisateur.objects.create_user
        self.client.force_login(cree("A", email="a@t.sn", matricule="A", password="x", role="admin"))
        for i, (avant, apres) in enumerate([("redaction", "redaction"), ("corriger", "corriger"), ("attente", "valide")]):
            d = cree(f"D{i}", email=f"d{i}@t.sn", matricule=f"D{i}", password="x", role="directeur")
            p = Programme.objects.create(statut_validation=avant, candidature=Candidature.objects.create(
                election=e, nom_liste=f"L{i}", directeur=d))
            self.client.post(reverse("admin:campagnes_programme_changelist"),
                             {"action": "valider_programmes", "_selected_action": [p.pk]})
            p.refresh_from_db()
            self.assertEqual(p.statut_validation, apres)
