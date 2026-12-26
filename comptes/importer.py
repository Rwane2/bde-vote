import csv
import io
import secrets

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from openpyxl import load_workbook

from elections.models import InscriptionElectorale

from .models import Utilisateur

OBLIGATOIRES = ("matricule", "email")
LIGNES_MAX = 5000
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # sans caractères ambigus (l/1, o/0, i)


def _normaliser(ligne):
    return {str(k).strip().lower(): v for k, v in ligne.items() if k is not None}


def lire_fichier(fichier):
    """Retourne une liste de dictionnaires (une ligne par étudiant)."""
    nom = fichier.name.lower()
    if nom.endswith(".csv"):
        try:
            texte = fichier.read().decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Fichier CSV illisible : enregistrez-le au format « CSV UTF-8 ».") from exc
        try:
            dialecte = csv.Sniffer().sniff(texte[:2048], delimiters=",;\t")
        except csv.Error:
            dialecte = csv.excel
        lignes = [_normaliser(r) for r in csv.DictReader(io.StringIO(texte), dialect=dialecte)]
    elif nom.endswith((".xlsx", ".xlsm")):
        try:
            feuille = load_workbook(fichier, read_only=True, data_only=True).active
            rows = feuille.iter_rows(values_only=True)
            entetes = [str(c).strip().lower() if c is not None else "" for c in next(rows)]
            lignes = []
            for r in rows:
                if any(c is not None for c in r):
                    lignes.append(dict(zip(entetes, r)))
                if len(lignes) > LIGNES_MAX:
                    break
        except Exception as exc:
            raise ValueError("Fichier Excel illisible.") from exc
    else:
        raise ValueError("Format non supporté : utilisez un fichier .csv ou .xlsx.")

    if not lignes:
        raise ValueError("Le fichier est vide.")
    if len(lignes) > LIGNES_MAX:
        raise ValueError(f"Le fichier dépasse {LIGNES_MAX} lignes : découpez-le.")
    for col in OBLIGATOIRES:
        if col not in lignes[0]:
            raise ValueError(f"Colonne obligatoire manquante : « {col} ».")
    return lignes


@transaction.atomic
def importer_etudiants(fichier, election):
    """Crée les comptes étudiants manquants et les inscrit sur la liste électorale."""
    lignes = lire_fichier(fichier)
    crees, inscrits, deja, erreurs = [], 0, 0, []
    existants = []  # comptes déjà présents, ajoutés à cette élection

    for i, l in enumerate(lignes, start=2):  # ligne 1 = en-têtes
        matricule = str(l.get("matricule") or "").strip()
        email = str(l.get("email") or "").strip().lower()
        nom = str(l.get("nom") or "").strip()
        prenom = str(l.get("prenom") or "").strip()
        filiere = str(l.get("filiere") or "").strip()
        if not matricule or not email:
            erreurs.append(f"Ligne {i} : matricule ou e-mail manquant.")
            continue

        user = Utilisateur.objects.filter(matricule=matricule).first()
        existait = user is not None
        if user is None:
            if Utilisateur.objects.filter(Q(email__iexact=email) | Q(username=matricule)).exists():
                erreurs.append(f"Ligne {i} : l'e-mail {email} ou l'identifiant {matricule} est déjà utilisé.")
                continue
            mdp = "".join(secrets.choice(ALPHABET) for _ in range(12))
            user = Utilisateur(username=matricule, matricule=matricule, email=email,
                               first_name=prenom, last_name=nom, filiere=filiere,
                               role=Utilisateur.Role.ETUDIANT, doit_changer_mdp=True)
            try:
                user.clean_fields(exclude=["username", "password"])
            except ValidationError as exc:
                erreurs.append(f"Ligne {i} : {' '.join(exc.messages)}")
                continue
            user.set_password(mdp)
            user.save()
            crees.append({"matricule": matricule, "nom": f"{prenom} {nom}".strip(), "mdp": mdp})
        elif user.role != Utilisateur.Role.ETUDIANT:
            erreurs.append(f"Ligne {i} : {matricule} n'est pas un compte étudiant.")
            continue

        _, cree = InscriptionElectorale.objects.get_or_create(election=election, electeur=user)
        if cree:
            inscrits += 1
            if existait:
                existants.append(matricule)
        else:
            deja += 1

    return {"crees": crees, "inscrits": inscrits, "deja": deja, "erreurs": erreurs,
            "existants": existants}


@transaction.atomic
def importer_et_journaliser(fichier, election, auteur):
    """Importe et inscrit l'import au journal d'administration : jamais l'un sans l'autre.

    Le journal contient les matricules, jamais les mots de passe.
    """
    rapport = importer_etudiants(fichier, election)
    crees = [c["matricule"] for c in rapport["crees"]]
    LogEntry.objects.create(
        user=auteur, content_type=ContentType.objects.get_for_model(election), object_id=str(election.pk),
        object_repr=str(election)[:200], action_flag=CHANGE,
        change_message=(
            f"Import d'électeurs, fichier « {fichier.name[:100]} » : {len(crees)} compte(s) créé(s), "
            f"{rapport['inscrits']} électeur(s) ajouté(s), {rapport['deja']} déjà inscrit(s), "
            f"{len(rapport['erreurs'])} ligne(s) ignorée(s). "
            f"Comptes créés et inscrits : {', '.join(crees) or 'aucun'}. "
            f"Comptes existants inscrits : {', '.join(rapport['existants']) or 'aucun'}."))
    return rapport
