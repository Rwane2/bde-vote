from django.urls import path

from . import views

urlpatterns = [
    path("", views.resultats, name="resultats"),
    path("export/", views.export_resultats, name="export_resultats"),
]
