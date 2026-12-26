from django.urls import path

from . import double_facteur, views

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("compte/", views.compte, name="compte"),
    path("compte/mot-de-passe/", views.ChangerMotDePasse.as_view(), name="changer_mdp"),
    path("compte/code/", double_facteur.demander_code, name="demander_code"),
    path("compte/code/activer/", double_facteur.activer_code, name="activer_code"),
    path("confidentialite/", views.confidentialite, name="confidentialite"),
    path("import/", views.import_etudiants, name="import_etudiants"),
]
