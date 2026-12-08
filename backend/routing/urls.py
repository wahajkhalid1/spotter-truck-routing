from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health),
    path("plan/", views.plan),
    path("corridor/", views.corridor),
    path("suggest/", views.suggest),
]
