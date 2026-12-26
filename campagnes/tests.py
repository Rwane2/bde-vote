import io
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from comptes.importer import importer_etudiants
from comptes.models import Utilisateur
from elections.models import Election


class ImportEtParcoursTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.e = Election.objects.create(
            titre="BDE", annee_universitaire="2026-2027", debut_campagne=now, fin_campagne=now + timedelta(days=1),
            debut_vote=now + timedelta(days=2), fin_vote=now + timedelta(days=3))

    def test_import_csv(self):
        contenu = "matricule;nom;prenom;email;filiere\nE1;Diop;Awa;awa@t.sn;Big Data\nE2;Fall;Moussa;m@t.sn;Big Data\n;X;Y;;\n"
        f = SimpleUploadedFile("etu.csv", contenu.encode())
        rapport = importer_etudiants(f, self.e)
        self.assertEqual(len(rapport["crees"]), 2)
        self.assertEqual(rapport["inscrits"], 2)
        self.assertEqual(len(rapport["erreurs"]), 1)
        # ré-import : pas de doublons
        f2 = SimpleUploadedFile("etu.csv", contenu.encode())
        rapport = importer_etudiants(f2, self.e)
        self.assertEqual(rapport["crees"], [])
        self.assertEqual(rapport["deja"], 2)

    def test_import_xlsx(self):
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active
        ws.append(["matricule", "nom", "prenom", "email", "filiere"])
        ws.append(["X1", "Ba", "Ali", "ali@t.sn", "Big Data"])
        buf = io.BytesIO(); wb.save(buf)
        rapport = importer_etudiants(SimpleUploadedFile("e.xlsx", buf.getvalue()), self.e)
        self.assertEqual(len(rapport["crees"]), 1)

    def test_role_etudiant_ne_peut_pas_importer(self):
        u = Utilisateur.objects.create_user("S", email="s@t.sn", matricule="S", password="x")
        self.client.force_login(u)
        self.assertEqual(self.client.get(reverse("import_etudiants")).status_code, 403)

    def test_directeur_soumet_programme_puis_verrou(self):
        d = Utilisateur.objects.create_user("D", email="d@t.sn", matricule="D", password="x", role="directeur")
        from campagnes.models import Candidature
        c = Candidature.objects.create(election=self.e, nom_liste="L", directeur=d)
        self.client.force_login(d)
        self.client.post(reverse("mon_programme"), {"resume": "R", "axes": "A\nB", "soumettre": "1"})
        c.refresh_from_db()
        self.assertEqual(c.programme.statut_validation, "attente")
        # en attente : non modifiable
        self.client.post(reverse("mon_programme"), {"resume": "Autre", "axes": "Z"})
        c.programme.refresh_from_db()
        self.assertEqual(c.programme.resume, "R")
