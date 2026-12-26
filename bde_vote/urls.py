from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path

from campagnes.views import fichier_protege

admin.site.site_header = "Administration BDE-Vote"
admin.site.site_title = "BDE-Vote"
admin.site.index_title = "Gérer le scrutin"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("connexion/", LoginView.as_view(), name="login"),
    path("deconnexion/", LogoutView.as_view(), name="logout"),
    path("", include("comptes.urls")),
    path("elections/", include("elections.urls")),
    path("listes/", include("campagnes.urls")),
    path("vote/", include("vote.urls")),
    path("resultats/", include("resultats.urls")),
    path("media/<path:chemin>", fichier_protege, name="fichier_protege"),
]
