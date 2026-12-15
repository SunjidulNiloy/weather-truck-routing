from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health),
    path("config", views.config),
    path("geocode", views.geocode),
    path("plan", views.plan),
    path("heatmap", views.heatmap),
]
