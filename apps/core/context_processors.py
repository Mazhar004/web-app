"""Template context shared by every page (nav, branding, theme)."""

from django.conf import settings

from .registry import registry


def platform(request):
    return {
        "platform_name": settings.PLATFORM_NAME,
        "platform_tagline": settings.PLATFORM_TAGLINE,
        "nav_subapps": registry.enabled(),
        "current_path": request.path,
    }
