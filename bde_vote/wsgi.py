"""
WSGI config for bde_vote project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bde_vote.settings')
os.environ.setdefault('DEBUG', '0')  # un vrai serveur démarre toujours en mode production

application = get_wsgi_application()

from comptes.demo import refuser_en_production  # noqa: E402  (après le chargement de Django)

refuser_en_production()
