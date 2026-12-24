"""Sub-app registry — the heart of the platform.

Every sub web app describes itself with a :class:`SubApp` and registers it from
its ``AppConfig.ready()``. The home hub then auto-discovers every registered
app, so adding a new one never means editing a central list of cards or routes.

    from apps.core.registry import SubApp, registry

    registry.register(SubApp(
        slug="weblocate",
        name="WebLocate",
        tagline="Pinpoint any server on Earth",
        description="...",
        url_name="weblocate:index",
        icon="globe",
        accent="cyan",
        category="Network",
    ))
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SubApp:
    """Display + routing metadata for one sub web app."""

    slug: str
    name: str
    tagline: str
    description: str
    url_name: str
    icon: str = "sparkles"  # key into templates/components/icons.html
    accent: str = "indigo"  # design-token accent used to re-skin the app
    category: str = "Tools"
    order: int = 100
    enabled: bool = True
    tags: tuple[str, ...] = field(default_factory=tuple)


class Registry:
    """In-memory registry of all sub-apps, populated at app-ready time."""

    def __init__(self) -> None:
        self._apps: dict[str, SubApp] = {}

    def register(self, subapp: SubApp) -> None:
        if subapp.slug in self._apps:
            raise ValueError(f"Sub-app slug '{subapp.slug}' is already registered.")
        self._apps[subapp.slug] = subapp

    def get(self, slug: str) -> SubApp | None:
        return self._apps.get(slug)

    def all(self) -> list[SubApp]:
        return sorted(self._apps.values(), key=lambda a: (a.order, a.name.lower()))

    def enabled(self) -> list[SubApp]:
        return [a for a in self.all() if a.enabled]

    def categories(self) -> list[str]:
        seen: list[str] = []
        for app in self.enabled():
            if app.category not in seen:
                seen.append(app.category)
        return seen

    def __len__(self) -> int:
        return len(self._apps)


# The single shared registry instance.
registry = Registry()
