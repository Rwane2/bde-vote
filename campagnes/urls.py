from django.urls import path

from . import views

urlpatterns = [
    path("", views.liste_listes, name="liste_listes"),
    path("ma-fiche/", views.ma_fiche, name="ma_fiche"),
    path("mon-programme/", views.mon_programme, name="mon_programme"),
    path("<int:pk>/", views.detail_liste, name="detail_liste"),
]
