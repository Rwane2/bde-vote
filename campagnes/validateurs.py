"""Contrôle des fichiers envoyés (formulaires des directeurs et administration)."""
from django.core.exceptions import ValidationError

LOGO_MAX = 2 * 1024 * 1024
PDF_MAX = 10 * 1024 * 1024
PIXELS_MAX = 4000
EXTENSIONS_LOGO = (".png", ".jpg", ".jpeg", ".webp")


def _nouveau(fichier):
    # Un fichier déjà enregistré a été contrôlé lors de son envoi.
    return not getattr(fichier, "_committed", False)


def valider_logo(fichier):
    if not _nouveau(fichier):
        return
    if fichier.size > LOGO_MAX:
        raise ValidationError("Le logo dépasse 2 Mo.")
    if not fichier.name.lower().endswith(EXTENSIONS_LOGO):
        raise ValidationError("Le nom du logo doit finir par .png, .jpg, .jpeg ou .webp.")
    from PIL import Image
    try:
        fichier.seek(0)
        image = Image.open(fichier, formats=("PNG", "JPEG", "WEBP"))
        largeur, hauteur = image.size
    except Exception as exc:
        raise ValidationError("Le logo doit être une image PNG, JPG ou WEBP.") from exc
    finally:
        fichier.seek(0)
    if max(largeur, hauteur) > PIXELS_MAX:
        raise ValidationError(f"Le logo dépasse {PIXELS_MAX} pixels de côté.")


def valider_pdf(fichier):
    if not _nouveau(fichier):
        return
    if fichier.size > PDF_MAX:
        raise ValidationError("Le document dépasse 10 Mo.")
    if not fichier.name.lower().endswith(".pdf"):
        raise ValidationError("Le nom du document doit finir par .pdf.")
    fichier.seek(0)
    debut = fichier.read(5)
    fichier.seek(0)
    if debut != b"%PDF-":
        raise ValidationError("Le document doit être un vrai fichier PDF.")
