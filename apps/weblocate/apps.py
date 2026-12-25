from django.apps import AppConfig


class WeblocateConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.weblocate"
    label = "weblocate"
    verbose_name = "WebLocate"

    def ready(self):
        from apps.core.registry import SubApp, registry

        registry.register(
            SubApp(
                slug="weblocate",
                name="WebLocate",
                tagline="Find a server’s location",
                description="Look up the location and network behind a domain or IP address.",
                url_name="weblocate:index",
                icon="globe",
                accent="cyan",
                category="Network",
                order=10,
                tags=("ip", "geolocation", "dns", "network"),
            )
        )
