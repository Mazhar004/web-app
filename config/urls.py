"""Root URL configuration.

Each sub web app owns a URL namespace and is mounted here. The home hub lives at
the root and auto-lists every registered sub-app.
"""

from django.contrib import admin
from django.urls import include, path

from apps.core.registry import registry

urlpatterns = [path("admin/", admin.site.urls)]

# Mount every registered sub-app at /<slug>/ automatically. The registry is
# populated by each app's AppConfig.ready() during startup, before this module
# is imported, so a new app added to SUBAPPS is routed with no edit here.
for _subapp in registry.all():
    if _subapp.slug == "core":
        continue
    urlpatterns.append(path(f"{_subapp.slug}/", include(f"apps.{_subapp.slug}.urls")))

# Keep the hub (root) last so its index does not shadow the sub-app routes.
urlpatterns.append(path("", include("apps.core.urls")))
