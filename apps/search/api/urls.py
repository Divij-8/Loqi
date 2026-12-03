from django.urls import path

from apps.search.api.views import LeadSearchView

urlpatterns = [
    path("api/v1/leads", LeadSearchView.as_view(), name="django-lead-search"),
]
