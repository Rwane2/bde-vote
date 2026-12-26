"""
ASGI config for bde_vote project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/asgi/
"""

import os
from concurrent.futures import ThreadPoolExecutor

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bde_vote.settings')
os.environ.setdefault('DEBUG', '0')  # un vrai serveur démarre toujours en mode production

application = get_asgi_application()

from comptes.demo import refuser_en_production  # noqa: E402  (après le chargement de Django)

# Dans un fil séparé : un serveur ASGI interdit l'accès direct à la base pendant le démarrage.
with ThreadPoolExecutor(1) as fil:
    fil.submit(refuser_en_production).result()
