from django.views.generic import TemplateView

from .registry import registry


class HomeView(TemplateView):
    """The hub: a launcher that auto-lists every registered sub web app."""

    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["subapps"] = registry.enabled()
        ctx["categories"] = registry.categories()
        return ctx
