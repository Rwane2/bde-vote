from django.urls import path

from . import views

urlpatterns = [
    path("", views.voter, name="voter"),
    path("merci/", views.merci, name="merci"),
]
