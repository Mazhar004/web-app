"""Shared pytest fixtures for the platform test-suite.

Everything here is deterministic and offline:

* ``override_settings`` injects fake WEBLOCATE / SIMILAR service config so the
  sub-apps believe they are "configured" without touching the real ``.env``.
* ``responses`` mocks every outbound ``requests`` call — no test ever hits the
  network. The few places that resolve DNS use ``socket.getaddrinfo``, which the
  individual tests monkeypatch.

The fixtures expose the exact fake URLs/keys so tests can register matching
``responses`` mocks against them.
"""

from __future__ import annotations

import socket

import pytest
from django.test import override_settings

# --- Fake service endpoints (never real hosts) ---------------------------
# Using clearly-fake .invalid / .test hosts guarantees that if a request ever
# escaped the `responses` mock it would fail loudly rather than reach a real API.
IP_API_URL = "https://ip-api.test/lookup"
IP_API_KEY = "test-ip-key"
GEOCODE_API_URL = "https://geocode.test/v1/json"
GEOCODE_API_KEY = "test-geocode-key"

TASTE_API_URL = "https://taste.test/api/similar"
TASTE_API_KEY = "test-taste-key"
OMDB_API_URL = "https://omdb.test/"
OMDB_API_KEY = "test-omdb-key"


WEBLOCATE_CONFIG = {
    "IP_API_URL": IP_API_URL,
    "IP_API_KEY": IP_API_KEY,
    "GEOCODE_API_URL": GEOCODE_API_URL,
    "GEOCODE_API_KEY": GEOCODE_API_KEY,
}

# A WebLocate config with reverse-geocoding intentionally disabled (blank), so
# the IP lookup is the *only* outbound call. Keeps the happy-path test to a
# single mocked request and avoids coupling field assertions to geocoding.
WEBLOCATE_CONFIG_NO_GEOCODE = {
    "IP_API_URL": IP_API_URL,
    "IP_API_KEY": IP_API_KEY,
    "GEOCODE_API_URL": "",
    "GEOCODE_API_KEY": "",
}

SIMILAR_CONFIG = {
    "TASTE_API_URL": TASTE_API_URL,
    "TASTE_API_KEY": TASTE_API_KEY,
    "OMDB_API_URL": OMDB_API_URL,
    "OMDB_API_KEY": OMDB_API_KEY,
}


@pytest.fixture
def weblocate_configured():
    """Activate a fully-configured WebLocate (IP API + geocoding)."""
    with override_settings(WEBLOCATE=WEBLOCATE_CONFIG):
        yield WEBLOCATE_CONFIG


@pytest.fixture
def weblocate_configured_no_geocode():
    """Activate WebLocate with only the IP API configured (no geocoding call)."""
    with override_settings(WEBLOCATE=WEBLOCATE_CONFIG_NO_GEOCODE):
        yield WEBLOCATE_CONFIG_NO_GEOCODE


@pytest.fixture
def similar_configured():
    """Activate a fully-configured Similar (taste + OMDB)."""
    with override_settings(SIMILAR=SIMILAR_CONFIG):
        yield SIMILAR_CONFIG


@pytest.fixture
def unconfigured_apps():
    """Force both sub-apps into their blank / not-configured state.

    Independent of whatever the developer's real ``.env`` contains, so the
    "not configured" assertions are deterministic in any environment.
    """
    blank_weblocate = {
        "IP_API_URL": "",
        "IP_API_KEY": "",
        "GEOCODE_API_URL": "",
        "GEOCODE_API_KEY": "",
    }
    blank_similar = {
        "TASTE_API_URL": "",
        "TASTE_API_KEY": "",
        "OMDB_API_URL": "",
        "OMDB_API_KEY": "",
    }
    with override_settings(WEBLOCATE=blank_weblocate, SIMILAR=blank_similar):
        yield


@pytest.fixture
def no_dns(monkeypatch):
    """Make any accidental DNS resolution fail instead of hitting the network.

    Tests that *expect* resolution monkeypatch ``socket.getaddrinfo`` themselves;
    this guards the rest so a stray lookup can never reach a real resolver.
    """

    def _boom(*args, **kwargs):  # pragma: no cover - only fires on misuse
        raise AssertionError("socket.getaddrinfo was called unexpectedly — a test tried real DNS.")

    monkeypatch.setattr(socket, "getaddrinfo", _boom)
