"""Tests for WebLocate — IP / domain geolocation with an SSRF guard.

Coverage:

* ``_configured`` / not-configured degradation (GET + POST render, no network);
* ``_is_public`` accepts genuine public IPs and rejects every private / reserved
  / loopback / link-local / multicast / unspecified class;
* ``_resolve`` for blank input, the "my"/self keywords, URL stripping, and DNS
  failure;
* the happy path: POST search=8.8.8.8 → ``result.ok`` with parsed fields, driven
  entirely by a mocked IP API response;
* the SSRF guard: a hostname resolving to a private IP yields ``result.error``;
* resilience: an IP API HTTP 500 surfaces a friendly error and never crashes.

Every outbound HTTP call is mocked with ``responses``; DNS is monkeypatched, so
nothing here touches the real network.
"""

from __future__ import annotations

import socket

import pytest
import responses
from django.urls import reverse

from apps.weblocate.views import LocationResult, _is_public, _resolve, lookup

# A realistic GeoIP API payload (only the fields the view reads).
IP_API_PAYLOAD = {
    "ip": "8.8.8.8",
    "isp": "Google LLC",
    "organization": "Google Public DNS",
    "city": "Mountain View",
    "district": "Santa Clara County",
    "country_name": "United States",
    "continent_name": "North America",
    "latitude": 37.751,
    "longitude": -97.822,
    "time_zone": {"current_time": "2026-05-31 12:34:56.000000-07:00"},
}


def patch_resolve_to(monkeypatch, ip: str) -> None:
    """Force ``socket.getaddrinfo`` to resolve any host to ``ip`` (offline)."""

    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


# --------------------------------------------------------------------------- #
# LocationResult dataclass contract
# --------------------------------------------------------------------------- #
class TestLocationResult:
    def test_ok_true_with_fields_and_no_error(self):
        assert LocationResult(query="x", fields={"IP Address": "8.8.8.8"}).ok is True

    def test_ok_false_when_no_fields(self):
        assert LocationResult(query="x", fields={}).ok is False

    def test_ok_false_when_error_present(self):
        assert LocationResult(query="x", fields={"a": 1}, error="boom").ok is False


# --------------------------------------------------------------------------- #
# _is_public
# --------------------------------------------------------------------------- #
class TestIsPublic:
    @pytest.mark.parametrize("ip", ["8.8.8.8", "1.1.1.1", "9.9.9.9", "2001:4860:4860::8888"])
    def test_public_ips_accepted(self, ip):
        assert _is_public(ip) is True

    @pytest.mark.parametrize(
        "ip",
        [
            "127.0.0.1",  # loopback
            "::1",  # loopback v6
            "10.0.0.1",  # private
            "192.168.1.1",  # private
            "172.16.0.1",  # private
            "169.254.0.1",  # link-local
            "224.0.0.1",  # multicast
            "0.0.0.0",  # unspecified
            "240.0.0.1",  # reserved
        ],
    )
    def test_non_public_ips_rejected(self, ip):
        assert _is_public(ip) is False

    def test_garbage_is_not_public(self):
        assert _is_public("not-an-ip") is False
        assert _is_public("") is False


# --------------------------------------------------------------------------- #
# _resolve
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestResolve:
    def _request(self, rf, remote_addr="203.0.113.7", **meta):
        req = rf.post("/weblocate/")
        req.META["REMOTE_ADDR"] = remote_addr
        req.META.update(meta)
        return req

    def test_blank_returns_none(self, rf):
        assert _resolve("", self._request(rf)) is None
        assert _resolve("   ", self._request(rf)) is None

    def test_self_keyword_uses_client_ip(self, rf):
        req = self._request(rf, remote_addr="198.51.100.23")
        assert _resolve("my", req) == "198.51.100.23"

    def test_self_keyword_prefers_forwarded_for(self, rf):
        req = self._request(
            rf, remote_addr="10.0.0.1", HTTP_X_FORWARDED_FOR="198.51.100.99, 10.0.0.1"
        )
        assert _resolve("self", req) == "198.51.100.99"

    def test_domain_is_resolved_via_getaddrinfo(self, rf, monkeypatch):
        patch_resolve_to(monkeypatch, "8.8.8.8")
        assert _resolve("google.com", self._request(rf)) == "8.8.8.8"

    def test_url_scheme_and_path_are_stripped(self, rf, monkeypatch):
        seen = {}

        def fake_getaddrinfo(host, port, *args, **kwargs):
            seen["host"] = host
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", port))]

        monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
        _resolve("https://example.com:8443/path?q=1", self._request(rf))
        assert seen["host"] == "example.com"

    def test_dns_failure_returns_none(self, rf, monkeypatch):
        def boom(*a, **k):
            raise socket.gaierror("nope")

        monkeypatch.setattr(socket, "getaddrinfo", boom)
        assert _resolve("does-not-exist.invalid", self._request(rf)) is None


# --------------------------------------------------------------------------- #
# Not configured: degrade gracefully, no network
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestNotConfigured:
    @responses.activate
    def test_get_renders_200_configured_false(self, client, unconfigured_apps):
        resp = client.get(reverse("weblocate:index"))
        assert resp.status_code == 200
        assert resp.context["configured"] is False
        assert resp.context["result"] is None
        # Zero outbound requests were registered or fired.
        assert len(responses.calls) == 0

    @responses.activate
    def test_post_when_unconfigured_yields_configured_false_result(
        self, client, unconfigured_apps, no_dns
    ):
        resp = client.post(reverse("weblocate:index"), {"search": "8.8.8.8"})
        assert resp.status_code == 200
        assert resp.context["configured"] is False
        result = resp.context["result"]
        assert result is not None
        assert result.configured is False
        assert result.ok is False
        # No DNS, no HTTP — the unconfigured branch short-circuits before both.
        assert len(responses.calls) == 0

    @responses.activate
    def test_lookup_unconfigured_returns_marker(self, unconfigured_apps, no_dns):
        result = lookup("8.8.8.8", request=None)
        assert result.configured is False
        assert result.ok is False


# --------------------------------------------------------------------------- #
# Happy path: POST 8.8.8.8 → parsed fields
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestLookupSuccess:
    @responses.activate
    def test_post_search_returns_parsed_fields(
        self, client, weblocate_configured_no_geocode, monkeypatch
    ):
        patch_resolve_to(monkeypatch, "8.8.8.8")
        responses.add(
            responses.GET,
            weblocate_configured_no_geocode["IP_API_URL"],
            json=IP_API_PAYLOAD,
            status=200,
        )

        resp = client.post(reverse("weblocate:index"), {"search": "8.8.8.8"})
        assert resp.status_code == 200
        result = resp.context["result"]
        assert result.ok is True
        assert result.error is None

        fields = result.fields
        assert fields["IP Address"] == "8.8.8.8"
        assert fields["ISP"] == "Google LLC"
        assert fields["Organization"] == "Google Public DNS"
        assert fields["City"] == "Mountain View"
        assert fields["Area"] == "Santa Clara County"
        assert fields["Country"] == "United States"
        assert fields["Continent"] == "North America"
        assert fields["Latitude"] == 37.751
        assert fields["Longitude"] == -97.822
        # Timestamp parsed into the friendly display format.
        assert "2026" in fields["Time"]
        # Exactly one outbound call (the IP API); geocoding is disabled.
        assert len(responses.calls) == 1

    @responses.activate
    def test_ip_api_called_with_key_and_resolved_ip(
        self, client, weblocate_configured_no_geocode, monkeypatch
    ):
        patch_resolve_to(monkeypatch, "8.8.8.8")
        responses.add(
            responses.GET,
            weblocate_configured_no_geocode["IP_API_URL"],
            json=IP_API_PAYLOAD,
            status=200,
        )
        client.post(reverse("weblocate:index"), {"search": "dns.google"})

        assert len(responses.calls) == 1
        sent = responses.calls[0].request
        assert "apiKey=test-ip-key" in sent.url
        assert "ip=8.8.8.8" in sent.url

    @responses.activate
    def test_successful_lookup_is_cached_in_session(
        self, client, weblocate_configured_no_geocode, monkeypatch
    ):
        patch_resolve_to(monkeypatch, "8.8.8.8")
        responses.add(
            responses.GET,
            weblocate_configured_no_geocode["IP_API_URL"],
            json=IP_API_PAYLOAD,
            status=200,
        )
        client.post(reverse("weblocate:index"), {"search": "8.8.8.8"})
        cached = client.session.get("weblocate_last")
        assert cached is not None
        assert cached["query"] == "8.8.8.8"
        assert cached["fields"]["IP Address"] == "8.8.8.8"


# --------------------------------------------------------------------------- #
# SSRF guard + error resilience
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestSsrfAndErrors:
    @responses.activate
    def test_private_resolution_is_rejected_no_http(
        self, client, weblocate_configured, monkeypatch
    ):
        """A host resolving to 127.0.0.1 must error out before any API call."""
        patch_resolve_to(monkeypatch, "127.0.0.1")
        # Register the IP API so that, if the guard failed, the call would be
        # captured here — letting us assert it was NEVER reached.
        responses.add(
            responses.GET, weblocate_configured["IP_API_URL"], json=IP_API_PAYLOAD, status=200
        )

        resp = client.post(reverse("weblocate:index"), {"search": "metadata.internal"})
        assert resp.status_code == 200
        result = resp.context["result"]
        assert result.ok is False
        assert result.error is not None
        assert "private" in result.error.lower() or "reserved" in result.error.lower()
        # The SSRF guard short-circuited: zero outbound calls.
        assert len(responses.calls) == 0

    @responses.activate
    def test_unresolvable_host_yields_error(self, client, weblocate_configured, monkeypatch):
        def boom(*a, **k):
            raise socket.gaierror("nxdomain")

        monkeypatch.setattr(socket, "getaddrinfo", boom)
        resp = client.post(reverse("weblocate:index"), {"search": "no-such.invalid"})
        result = resp.context["result"]
        assert result.ok is False
        assert "resolve" in result.error.lower()
        assert len(responses.calls) == 0

    @responses.activate
    def test_api_500_surfaces_friendly_error(
        self, client, weblocate_configured_no_geocode, monkeypatch
    ):
        patch_resolve_to(monkeypatch, "8.8.8.8")
        responses.add(
            responses.GET,
            weblocate_configured_no_geocode["IP_API_URL"],
            status=500,
        )
        resp = client.post(reverse("weblocate:index"), {"search": "8.8.8.8"})
        assert resp.status_code == 200
        result = resp.context["result"]
        assert result.ok is False
        assert result.error is not None
        assert "unavailable" in result.error.lower()

    @responses.activate
    def test_api_invalid_json_surfaces_error(
        self, client, weblocate_configured_no_geocode, monkeypatch
    ):
        patch_resolve_to(monkeypatch, "8.8.8.8")
        responses.add(
            responses.GET,
            weblocate_configured_no_geocode["IP_API_URL"],
            body="<html>not json</html>",
            status=200,
            content_type="text/html",
        )
        resp = client.post(reverse("weblocate:index"), {"search": "8.8.8.8"})
        result = resp.context["result"]
        assert result.ok is False
        assert result.error is not None

    @responses.activate
    def test_empty_post_has_no_result_and_no_network(self, client, weblocate_configured, no_dns):
        resp = client.post(reverse("weblocate:index"), {"search": "   "})
        assert resp.status_code == 200
        assert resp.context["result"] is None
        assert len(responses.calls) == 0


# --------------------------------------------------------------------------- #
# export_pdf companion view
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestExportPdf:
    def test_export_pdf_renders_with_no_cached_data(self, client):
        resp = client.get(reverse("weblocate:pdf"))
        assert resp.status_code == 200
        assert resp.context["data"] is None
