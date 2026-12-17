from django.urls import path

from .views import MyReportsView, ReportCreateView

urlpatterns = [
    path("reports/", ReportCreateView.as_view()),
    path("reports/my/", MyReportsView.as_view()),
]
