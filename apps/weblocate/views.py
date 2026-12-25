"""WebLocate — resolve a web/IP address to its server's geographic location.

Hardened rewrite of the original view:

* no per-request state stored on the view instance;
* every outbound request has an explicit timeout;
* failures are caught narrowly and surfaced as friendly messages;
* private / reserved IPs are rejected (defense-in-depth against SSRF recon);
* missing API credentials degrade to a "not configured" state instead of 500s.
"""

from __future__ import annotations

import ipaddress
import secrets
import socket
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.shortcuts import render
from django.views import View

SELF_KEYWORDS = {"my", "own", "current", "me", "self"}
PRIVATE_IPV4_NETWORKS = tuple(
    ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
REPORT_HISTORY_LIMIT = 5


@dataclass
class LocationResult:
    query: str
    fields: dict = field(default_factory=dict)
    error: str | None = None
    configured: bool = True

    @property
    def ok(self) -> bool:
        return bool(self.fields) and not self.error


def _conf() -> dict:
    return settings.WEBLOCATE


def _configured() -> bool:
    c = _conf()
    return bool(c.get("IP_API_URL") and c.get("IP_API_KEY"))


def _client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def _local_self_lookup(query: str, request) -> bool:
    """Only use the server's outbound IP for direct, local Compose searches."""
    if not _conf().get("LOCAL_SELF_LOOKUP") or query.strip().lower() not in SELF_KEYWORDS:
        return False
    if any(request.headers.get(h) for h in ("Forwarded", "X-Forwarded-For", "X-Real-IP")):
        return False
    try:
        peer = ipaddress.ip_address(request.META.get("REMOTE_ADDR", ""))
    except ValueError:
        return False
    return (
        peer.is_loopback or any(peer in network for network in PRIVATE_IPV4_NETWORKS)
    ) and urlsplit("//" + request.get_host()).hostname in {"localhost", "127.0.0.1", "::1"}


def _resolve(raw: str, request) -> str | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    if raw.lower() in SELF_KEYWORDS:
        return _client_ip(request) or None
    # Handle unbracketed IPv6 before URL parsing interprets colons as port separators.
    with suppress(ValueError):
        return str(ipaddress.ip_address(raw))
    try:
        url = urlsplit(raw if "://" in raw or raw.startswith("//") else "//" + raw)
        host = url.hostname
        if not host or url.username is not None or url.port == 0:
            return None
        if len(host.encode("idna").rstrip(b".")) > 253 or "\x00" in host:
            return None
    except ValueError:  # Includes UnicodeError for invalid IDNA labels and malformed ports.
        return None
    with suppress(ValueError):
        return str(ipaddress.ip_address(host))
    try:
        return socket.getaddrinfo(host, 80)[0][4][0]
    except (OSError, IndexError, UnicodeError):
        return None


def _is_public(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_global and not (addr.is_reserved or addr.is_multicast or "%" in ip)


def _format_time(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value).strftime("%d %b %Y · %A · %I:%M %p")
    except ValueError:
        return None


def _text(value) -> str | None:
    if isinstance(value, str):
        return value.strip() or None
    return None


def _coordinates(location: dict) -> tuple[float | None, float | None]:
    lat, lon = location.get("latitude"), location.get("longitude")
    if isinstance(lat, bool) or isinstance(lon, bool):
        return None, None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError, OverflowError):
        return None, None
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None, None


def _reverse_geocode(lat, lon) -> str | None:
    c = _conf()
    if not (c.get("GEOCODE_API_URL") and c.get("GEOCODE_API_KEY")) or lat is None or lon is None:
        return None
    try:
        resp = requests.get(
            c["GEOCODE_API_URL"],
            params={
                "q": f"{lat},{lon}",
                "key": c["GEOCODE_API_KEY"],
                "language": "en",
                "pretty": 1,
            },
            timeout=settings.HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        return _text(resp.json()["results"][0]["formatted"])
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
        return None


def _fetch_location(ip: str | None) -> dict:
    c = _conf()
    # Requests omits an ip of None, asking IPGeolocation for the caller's public IP.
    resp = requests.get(
        c["IP_API_URL"],
        params={"apiKey": c["IP_API_KEY"], "ip": ip},
        timeout=settings.HTTP_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    if (
        not isinstance(data, dict)
        or data.get("error")
        or data.get("errors")
        or data.get("success") is False
        or data.get("status") in ("fail", "error", "failed")
    ):
        raise ValueError("Invalid geolocation response")
    if ip is None:
        if not _is_public(str(data.get("ip", ""))):
            raise ValueError("Missing public caller IP")
    elif "ip" in data and ipaddress.ip_address(str(data["ip"])) != ipaddress.ip_address(ip):
        raise ValueError("Unexpected IP address in geolocation response")
    return data


def _location_fields(data: dict, ip: str) -> dict:
    # IPGeolocation v3 nests fields previously returned at the top level.
    location = data.get("location", data)
    if not isinstance(location, dict):
        raise ValueError("Invalid location")
    city = _text(location.get("city"))
    country = _text(location.get("country_name"))
    lat, lon = _coordinates(location)
    if not (city or country) and lat is None:
        raise ValueError("Missing location")

    def detail(section, field):
        group = data.get(section)
        return _text(group.get(field)) if isinstance(group, dict) else None

    isp = _text(data.get("isp")) or detail("asn", "organization")
    full_address = _reverse_geocode(lat, lon)
    fields = {
        "Time": _format_time(detail("time_zone", "current_time")),
        "IP Address": ip,
        "ISP": isp,
        "Organization": _text(data.get("organization")) or detail("company", "name") or isp,
        "Full Address": full_address,
        "Area": _text(location.get("district"))
        or (", ".join(full_address.split(",")[:2]) if full_address else None),
        "City": city,
        "Country": country,
        "Continent": _text(location.get("continent_name")),
        "Latitude": lat,
        "Longitude": lon,
    }
    return {k: v for k, v in fields.items() if v is not None}


def lookup(query: str, request) -> LocationResult:
    if not _configured():
        return LocationResult(query=query, configured=False)

    ip = _resolve(query, request)
    if not ip:
        return LocationResult(
            query=query,
            error="Could not resolve that address. Try a domain like google.com, an IP, or 'my'.",
        )
    target = ip if _is_public(ip) else None
    if target is None and not _local_self_lookup(query, request):
        return LocationResult(
            query=query,
            error="That address resolves to a private or reserved network and can't be located.",
        )

    try:
        data = _fetch_location(target)
        fields = _location_fields(data, target or data["ip"])
    except ValueError:
        return LocationResult(
            query=query, error="Received an unexpected response from the geolocation service."
        )
    except requests.RequestException:
        return LocationResult(
            query=query, error="The geolocation service is unavailable right now. Please try again."
        )
    return LocationResult(query=query, fields=fields)


class IndexView(View):
    template_name = "weblocate/index.html"

    def get(self, request):
        return render(request, self.template_name, {"result": None, "configured": _configured()})

    def post(self, request):
        query = request.POST.get("search", "").strip()
        result = lookup(query, request) if query else None
        report_id = None
        if result and result.ok:
            # Bind each print link to the target displayed in that tab.
            report_id = secrets.token_urlsafe(12)
            report = {"query": result.query, "fields": result.fields}
            reports = request.session.get("weblocate_reports", {})
            reports[report_id] = report
            if len(reports) > REPORT_HISTORY_LIMIT:
                del reports[next(iter(reports))]
            request.session["weblocate_reports"] = reports
            request.session["weblocate_last"] = report
        return render(
            request,
            self.template_name,
            {"result": result, "configured": _configured(), "report_id": report_id},
        )


def export_pdf(request):
    """Show the selected report, or the latest one for the original shortcut."""
    if "report" in request.GET:
        data = request.session.get("weblocate_reports", {}).get(request.GET["report"])
    else:
        data = request.session.get("weblocate_last")
    return render(request, "weblocate/pdf.html", {"data": data})
