from django.apps import AppConfig


class SimilarConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.similar"
    label = "similar"
    verbose_name = "Similar"

    def ready(self):
        from apps.core.registry import SubApp, registry

        registry.register(
            SubApp(
                slug="similar",
                name="Similar",
                tagline="Find your next favorite",
                description="Find movies and TV shows like the ones you already love.",
                url_name="similar:index",
                icon="film",
                accent="violet",
                category="Entertainment",
                order=20,
                tags=("movies", "tv", "recommendations", "imdb"),
            )
        )
