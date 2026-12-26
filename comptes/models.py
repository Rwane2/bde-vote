from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import F
from django.utils import timezone


class Utilisateur(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrateur"
        DIRECTEUR = "directeur", "Directeur de campagne"
        ETUDIANT = "etudiant", "Étudiant"

    matricule = models.CharField(max_length=30, unique=True)
    email = models.EmailField(unique=True)
    filiere = models.CharField("filière", max_length=100, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.ETUDIANT)
    doit_changer_mdp = models.BooleanField(
        "mot de passe provisoire", default=False,
        help_text="La personne devra choisir un nouveau mot de passe à sa prochaine connexion.")

    REQUIRED_FIELDS = ["email", "matricule"]

    def save(self, *args, **kwargs):
        # Le rôle décide seul des droits : les perdre ou les gagner suit toujours le rôle.
        # Exception à la création : « createsuperuser » crée un administrateur.
        if self._state.adding and self.is_superuser:
            self.role = self.Role.ADMIN
        self.is_staff = self.is_superuser = self.role == self.Role.ADMIN
        champs = kwargs.get("update_fields")
        if champs is not None and "role" in champs:
            kwargs["update_fields"] = {*champs, "is_staff", "is_superuser"}
        super().save(*args, **kwargs)

    def anonymiser(self):
        """Efface l'identité et ferme le compte. L'inscription reste : la participation est inchangée."""
        self.username = self.matricule = f"anonyme-{self.pk}"
        self.email = f"anonyme-{self.pk}@anonyme.invalid"
        self.first_name = self.last_name = self.filiere = ""
        self.last_login = None
        self.is_active = self.doit_changer_mdp = False
        self.set_unusable_password()
        self.save()
        self.echecs_connexion.all().delete()

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.matricule})"


class TentativeConnexion(models.Model):
    """Compteur d'échecs de connexion. « cle » est une empreinte : ni identifiant ni adresse en clair."""
    cle = models.CharField(max_length=64, unique=True)
    echecs = models.PositiveIntegerField(default=0)
    debut = models.DateTimeField(default=timezone.now, db_index=True)

    @classmethod
    def purger(cls, duree):
        cls.objects.filter(debut__lt=timezone.now() - duree).delete()

    @classmethod
    def compter(cls, cle):
        essai, _ = cls.objects.get_or_create(cle=cle)
        cls.objects.filter(pk=essai.pk).update(echecs=F("echecs") + 1)
        return cls.objects.filter(pk=essai.pk).values_list("echecs", flat=True).first() or 1


class CodeAdministrateur(models.Model):
    """Code à 6 chiffres d'un administrateur (voir double_facteur.py)."""
    user = models.OneToOneField(Utilisateur, on_delete=models.CASCADE, related_name="code_administrateur")
    secret = models.CharField(max_length=64)
    confirme = models.BooleanField(default=False)
    dernier_pas = models.BigIntegerField(default=0)  # dernier code accepté : il ne ressert pas
    secours = models.JSONField(default=list)  # empreintes des codes de secours, jamais les codes


class EchecConnexion(models.Model):
    """Connexions ratées, visibles dans l'administration et effacées après 30 jours.

    Le texte saisi n'est JAMAIS enregistré : on tape parfois son mot de passe à la place de l'identifiant.
    Les essais d'une même adresse sur un même compte sont regroupés sur une ligne par quart d'heure.
    """
    CONSERVATION = timedelta(days=30)
    REGROUPEMENT = timedelta(minutes=15)

    compte = models.ForeignKey(
        Utilisateur, null=True, blank=True, on_delete=models.SET_NULL, related_name="echecs_connexion")
    adresse = models.CharField("adresse Internet", max_length=45, blank=True)
    nombre = models.PositiveIntegerField("essais", default=1)
    bloque = models.BooleanField("blocage", default=False)
    debut = models.DateTimeField("premier essai", default=timezone.now)
    dernier = models.DateTimeField("dernier essai", default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "connexion ratée"
        verbose_name_plural = "connexions ratées"
        ordering = ["-dernier"]

    @classmethod
    def effacer_anciens(cls):
        cls.objects.filter(dernier__lt=timezone.now() - cls.CONSERVATION).delete()

    @classmethod
    def noter(cls, identifiant, adresse, bloque):
        cls.effacer_anciens()
        maintenant, adresse = timezone.now(), adresse[:45]
        compte = Utilisateur.objects.filter(username=identifiant).first()
        ligne = cls.objects.filter(
            compte=compte, adresse=adresse, debut__gte=maintenant - cls.REGROUPEMENT).first()
        if ligne is None:
            cls.objects.create(compte=compte, adresse=adresse, bloque=bloque, debut=maintenant, dernier=maintenant)
            return
        changements = {"nombre": F("nombre") + 1, "dernier": maintenant}
        if bloque:
            changements["bloque"] = True
        cls.objects.filter(pk=ligne.pk).update(**changements)

    def __str__(self):
        return f"{self.compte or 'Identifiant inconnu'}, {self.nombre} essai(s)"
