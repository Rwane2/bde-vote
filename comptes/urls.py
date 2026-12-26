from django.urls import path

from . import views

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("compte/", views.compte, name="compte"),
    path("compte/mot-de-passe/", views.ChangerMotDePasse.as_view(), name="changer_mdp"),
    path("import/", views.import_etudiants, name="import_etudiants"),
]
