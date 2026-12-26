"""Code à 6 chiffres des administrateurs (norme TOTP, comme Google Authenticator).

Un mot de passe volé ne suffit plus : il faut aussi le téléphone, ou un code de secours.
"""
import secrets
import time

import pyotp
import segno
from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache

from .decorators import role_required
from .importer import ALPHABET
from .models import CodeAdministrateur, EchecConnexion, TentativeConnexion
from .securite import DUREE_BLOCAGE, ESSAIS_MAX, SESSION_VERIFIEE, adresse_ip

DUREE_CODE = 30  # secondes
NOMBRE_SECOURS = 8


def _empreinte(code):
    return salted_hmac("code-de-secours", code, algorithm="sha256").hexdigest()


def _normaliser(code):
    return "".join(code.lower().split()).replace("-", "")


def verifier(appareil, saisie):
    """Accepte le code du téléphone, ou un code de secours. Chaque code ne sert qu'une fois."""
    code = _normaliser(saisie)
    totp = pyotp.TOTP(appareil.secret, interval=DUREE_CODE)
    maintenant = int(time.time()) // DUREE_CODE
    for pas in (maintenant - 1, maintenant, maintenant + 1):  # tolère une horloge décalée de 30 secondes
        if constant_time_compare(totp.at(pas * DUREE_CODE), code):
            # Mise à jour conditionnelle : le même code envoyé deux fois n'est accepté qu'une fois.
            return bool(CodeAdministrateur.objects.filter(pk=appareil.pk, dernier_pas__lt=pas).update(dernier_pas=pas))
    with transaction.atomic():
        actuel = CodeAdministrateur.objects.select_for_update().get(pk=appareil.pk)
        empreinte = _empreinte(code)
        if empreinte in actuel.secours:
            actuel.secours.remove(empreinte)
            actuel.save(update_fields=["secours"])
            return True
    return False


def _journal(user, texte):
    LogEntry.objects.create(user=user, content_type=ContentType.objects.get_for_model(user), object_id=str(user.pk),
                            object_repr=str(user)[:200], action_flag=CHANGE, change_message=texte)


def _ouvrir(request, appareil):
    request.session.cycle_key()
    request.session[SESSION_VERIFIEE] = appareil.pk


@never_cache
@role_required("admin")
def demander_code(request):
    """Deuxième étape de la connexion d'un administrateur."""
    appareil = CodeAdministrateur.objects.filter(user=request.user, confirme=True).first()
    if appareil is None or request.session.get(SESSION_VERIFIEE) == appareil.pk:
        return redirect("accueil")
    suite = request.POST.get("next") or request.GET.get("next") or ""
    erreur = None
    if request.method == "POST":
        cle = salted_hmac("code", str(request.user.pk), algorithm="sha256").hexdigest()
        TentativeConnexion.purger(DUREE_BLOCAGE)
        essais = TentativeConnexion.compter(cle)
        if essais <= ESSAIS_MAX and verifier(appareil, request.POST.get("code", "")):
            TentativeConnexion.objects.filter(cle=cle).delete()
            _ouvrir(request, appareil)
            if url_has_allowed_host_and_scheme(suite, {request.get_host()}, request.is_secure()):
                return redirect(suite)
            return redirect("accueil")
        EchecConnexion.noter(request.user.username, adresse_ip(request), bloque=essais >= ESSAIS_MAX)
        erreur = ("Trop d'essais. Réessayez dans 15 minutes." if essais >= ESSAIS_MAX
                  else "Code incorrect ou déjà utilisé. Attendez le code suivant et réessayez.")
    return render(request, "comptes/code.html", {"erreur": erreur, "next": suite})


@never_cache
@role_required("admin")
def activer_code(request):
    """Relie le téléphone de l'administrateur, puis affiche une seule fois ses codes de secours."""
    appareil, _ = CodeAdministrateur.objects.get_or_create(
        user=request.user, defaults={"secret": pyotp.random_base32()})
    if appareil.confirme:
        return redirect("compte")
    erreur = None
    if request.method == "POST":
        if verifier(appareil, request.POST.get("code", "")):
            codes = ["".join(secrets.choice(ALPHABET) for _ in range(10)) for _ in range(NOMBRE_SECOURS)]
            CodeAdministrateur.objects.filter(pk=appareil.pk).update(
                confirme=True, secours=[_empreinte(c) for c in codes])
            _ouvrir(request, appareil)
            _journal(request.user, "Code à 6 chiffres activé.")
            messages.success(request, "Le code à 6 chiffres est activé.")
            return render(request, "comptes/codes_secours.html", {"codes": [f"{c[:5]}-{c[5:]}" for c in codes]})
        erreur = "Code incorrect. Vérifiez l'heure de votre téléphone et réessayez."
    adresse = pyotp.TOTP(appareil.secret).provisioning_uri(name=request.user.username, issuer_name="BDE-Vote")
    return render(request, "comptes/activer_code.html", {
        "erreur": erreur, "qr": segno.make(adresse, error="m").svg_data_uri(scale=5, border=3),
        "cle": " ".join(appareil.secret[i:i + 4] for i in range(0, len(appareil.secret), 4))})
