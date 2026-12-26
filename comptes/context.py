from django.conf import settings


def ecole(request):
    """Rend l'identité de l'école (logo, contacts...) disponible dans tous les gabarits."""
    return {"ECOLE": settings.ECOLE}
