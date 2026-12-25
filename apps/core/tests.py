"""Tests for the core hub: the SubApp registry and the home launcher view.

The registry is the heart of the platform, so it gets thorough unit coverage of
registration, ordering, de-duplication and lookup. The hub view is checked end
to end: GET "/" returns 200 and surfaces every enabled sub-app in context.

All registry-ordering tests build their *own* fresh ``Registry`` instance so
they never depend on (or mutate) the shared module-level ``registry`` that the
real apps register into at startup.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest
import responses
from django.urls import reverse

from apps.core.registry import Registry, SubApp, registry


def make_app(slug: str, **overrides) -> SubApp:
    """Build a SubApp with sensible defaults, overridable per test."""
    params = dict(
        slug=slug,
        name=slug.title(),
        tagline=f"{slug} tagline",
        description=f"{slug} description",
        url_name=f"{slug}:index",
    )
    params.update(overrides)
    return SubApp(**params)


# --------------------------------------------------------------------------- #
# SubApp dataclass
# --------------------------------------------------------------------------- #
class TestSubApp:
    def test_defaults(self):
        app = make_app("demo")
        assert app.icon == "sparkles"
        assert app.accent == "indigo"
        assert app.category == "Tools"
        assert app.order == 100
        assert app.enabled is True
        assert app.tags == ()

    def test_is_frozen(self):
        """SubApp is a frozen dataclass — display metadata is immutable."""
        app = make_app("demo")
        with pytest.raises(FrozenInstanceError):
            app.name = "mutated"  # type: ignore[misc]

    def test_tags_default_is_empty_per_instance(self):
        """Each instance gets an empty tags tuple (no shared mutable default)."""
        a = make_app("a")
        b = make_app("b")
        assert a.tags == () and b.tags == ()


# --------------------------------------------------------------------------- #
# Registry: register / get
# --------------------------------------------------------------------------- #
class TestRegistryRegisterGet:
    def test_register_and_get_hit(self):
        reg = Registry()
        app = make_app("alpha")
        reg.register(app)
        assert reg.get("alpha") is app

    def test_get_miss_returns_none(self):
        reg = Registry()
        assert reg.get("nope") is None

    def test_len_reflects_registrations(self):
        reg = Registry()
        assert len(reg) == 0
        reg.register(make_app("alpha"))
        reg.register(make_app("beta"))
        assert len(reg) == 2

    def test_duplicate_slug_raises_value_error(self):
        reg = Registry()
        reg.register(make_app("dup"))
        with pytest.raises(ValueError) as exc:
            reg.register(make_app("dup", name="Other"))
        assert "dup" in str(exc.value)

    def test_duplicate_slug_does_not_overwrite(self):
        """A rejected duplicate must leave the original registration intact."""
        reg = Registry()
        original = make_app("dup", name="Original")
        reg.register(original)
        with pytest.raises(ValueError):
            reg.register(make_app("dup", name="Replacement"))
        assert reg.get("dup") is original
        assert len(reg) == 1


# --------------------------------------------------------------------------- #
# Registry: all / enabled / categories ordering
# --------------------------------------------------------------------------- #
class TestRegistryOrdering:
    def test_all_sorted_by_order_then_name(self):
        reg = Registry()
        # Insert out of order; two share order=10 to exercise the name tie-break.
        reg.register(make_app("gamma", name="Gamma", order=20))
        reg.register(make_app("beta", name="Beta", order=10))
        reg.register(make_app("alpha", name="Alpha", order=10))
        assert [a.slug for a in reg.all()] == ["alpha", "beta", "gamma"]

    def test_all_name_tiebreak_is_case_insensitive(self):
        reg = Registry()
        reg.register(make_app("upper", name="Apple", order=5))
        reg.register(make_app("lower", name="banana", order=5))
        # Case-insensitive: "Apple" (a) sorts before "banana" (b).
        assert [a.slug for a in reg.all()] == ["upper", "lower"]

    def test_enabled_filters_disabled_but_keeps_order(self):
        reg = Registry()
        reg.register(make_app("on1", name="On One", order=10))
        reg.register(make_app("off", name="Off", order=15, enabled=False))
        reg.register(make_app("on2", name="On Two", order=20))
        enabled = reg.enabled()
        assert [a.slug for a in enabled] == ["on1", "on2"]
        assert all(a.enabled for a in enabled)

    def test_categories_first_seen_order_over_enabled(self):
        reg = Registry()
        reg.register(make_app("net1", name="Net One", order=10, category="Network"))
        reg.register(make_app("ent1", name="Ent One", order=20, category="Entertainment"))
        # Second Network app must NOT add a duplicate category.
        reg.register(make_app("net2", name="Net Two", order=30, category="Network"))
        reg.register(make_app("tool1", name="Tool One", order=40, category="Tools"))
        assert reg.categories() == ["Network", "Entertainment", "Tools"]

    def test_categories_ignores_disabled_apps(self):
        reg = Registry()
        reg.register(make_app("net1", name="Net One", order=10, category="Network"))
        reg.register(make_app("hidden", name="Hidden", order=20, category="Secret", enabled=False))
        assert reg.categories() == ["Network"]

    def test_categories_no_duplicates(self):
        reg = Registry()
        for i in range(3):
            reg.register(make_app(f"a{i}", name=f"A{i}", order=i, category="Same"))
        assert reg.categories() == ["Same"]


# --------------------------------------------------------------------------- #
# The shared registry: the real apps register themselves at startup
# --------------------------------------------------------------------------- #
class TestSharedRegistry:
    def test_weblocate_and_similar_are_registered(self):
        slugs = {a.slug for a in registry.all()}
        assert {"weblocate", "similar"} <= slugs

    def test_weblocate_metadata(self):
        app = registry.get("weblocate")
        assert app is not None
        assert app.name == "WebLocate"
        assert app.url_name == "weblocate:index"
        assert app.category == "Network"
        assert app.enabled is True

    def test_similar_metadata(self):
        app = registry.get("similar")
        assert app is not None
        assert app.name == "Similar"
        assert app.url_name == "similar:index"
        assert app.category == "Entertainment"
        assert app.enabled is True

    def test_weblocate_orders_before_similar(self):
        """order=10 (weblocate) must come before order=20 (similar)."""
        enabled_slugs = [a.slug for a in registry.enabled()]
        assert enabled_slugs.index("weblocate") < enabled_slugs.index("similar")


# --------------------------------------------------------------------------- #
# Home hub view
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestHomeView:
    def test_get_home_returns_200(self, client):
        resp = client.get(reverse("core:home"))
        assert resp.status_code == 200

    def test_root_url_resolves_to_home(self, client):
        """The hub is mounted at the site root, not just at the named route."""
        assert reverse("core:home") == "/"
        assert client.get("/").status_code == 200

    def test_context_subapps_includes_weblocate_and_similar(self, client):
        resp = client.get(reverse("core:home"))
        subapps = resp.context["subapps"]
        slugs = {a.slug for a in subapps}
        assert "weblocate" in slugs
        assert "similar" in slugs

    def test_context_subapps_matches_enabled_registry(self, client):
        resp = client.get(reverse("core:home"))
        assert [a.slug for a in resp.context["subapps"]] == [a.slug for a in registry.enabled()]

    def test_context_categories_present(self, client):
        resp = client.get(reverse("core:home"))
        categories = resp.context["categories"]
        assert "Network" in categories
        assert "Entertainment" in categories


# --------------------------------------------------------------------------- #
# Cross-app smoke test: every enabled sub-app renders its index offline
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestSubAppSmoke:
    """Auto-discovered smoke coverage for every registered sub-app.

    For each enabled SubApp we ``reverse`` its declared ``url_name`` and GET it.
    With both services forced to their blank / not-configured state, the index
    pages must render (200) **without any outbound HTTP** — the ``responses``
    activation (with nothing registered) turns a stray network call into a hard
    failure, proving the unconfigured states never touch the wire.
    """

    @pytest.mark.parametrize(
        "subapp",
        registry.enabled(),
        ids=[a.slug for a in registry.enabled()],
    )
    @responses.activate
    def test_enabled_subapp_index_renders_offline(self, client, unconfigured_apps, subapp):
        url = reverse(subapp.url_name)
        resp = client.get(url)
        assert resp.status_code == 200, f"{subapp.slug} GET {url} -> {resp.status_code}"
        # No sub-app may perform real HTTP while rendering its landing page.
        assert len(responses.calls) == 0, f"{subapp.slug} made an outbound request on GET"

    def test_smoke_covers_known_apps(self):
        """Guard: the parametrized smoke set actually includes our two apps."""
        slugs = {a.slug for a in registry.enabled()}
        assert {"weblocate", "similar"} <= slugs
