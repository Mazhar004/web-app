from django.urls import path

from .views import IndexView, export_pdf

app_name = "weblocate"

urlpatterns = [
    path("", IndexView.as_view(), name="index"),
    path("export.pdf", export_pdf, name="pdf"),
]
