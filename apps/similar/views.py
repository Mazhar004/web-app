"""Similar — find movies / TV series similar to a given title.

Hardened rewrite: explicit timeouts on every call, narrow error handling, no
per-request state on the view, and graceful degradation when API keys are absent.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from time import monotonic
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.core.cache import cache
from django.shortcuts import render
from django.views import View

from . import catalog

_PER_TYPE = 4
_BLOCKED = "similar:tastedive:forbidden"
# Identify this client to TasteDive. Generic Requests defaults can receive a
# Cloudflare HTML block page instead of the API's JSON response.
_TASTE_HEADERS = {
    "User-Agent": "MazharApps-Similar/1.0 (+https://prince004.pythonanywhere.com/similar/)",
    "Accept": "application/json",
}
# Bound outbound concurrency across searches in each Django process.
_POOL = (
    ThreadPoolExecutor(max_workers=2 * _PER_TYPE, thread_name_prefix="similar")
    if settings.SIMILAR_USE_THREADS
    else None
)


@dataclass
class RecommendResult:
    query: str
    items: list[dict] = field(default_factory=list)
    error: str | None = None
    configured: bool = True
    genre_match: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.items) and not self.error


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _configured() -> bool:
    required = ("TASTE_API_URL", "TASTE_API_KEY", "OMDB_API_URL", "OMDB_API_KEY")
    return all(_text(settings.SIMILAR.get(key)) for key in required)


def _web_url(value) -> str:
    url = _text(value)
    if "\\" in url or any(c.isspace() or not c.isprintable() for c in url):
        return ""
    try:
        parts = urlsplit(url)
        if parts.scheme in {"http", "https"} and parts.hostname and parts.username is None:
            return url
    except ValueError:
        pass
    return ""


def _fetch(
    url: str, params: dict, *, headers: dict[str, str] | None = None, timeout: float | None = None
) -> dict:
    if timeout is None:
        timeout = settings.HTTP_TIMEOUT
    resp = requests.get(url, params=params, headers=headers, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def _batch(fetch, jobs):
    """Return successful results and any error in the same batch."""
    budget = min(settings.HTTP_TIMEOUT, 10)
    results = []
    if _POOL is None or not settings.SIMILAR_USE_THREADS:
        # On threadless hosts each call shares the remaining batch budget.
        deadline = monotonic() + budget
        error = None
        for args in jobs:
            remaining = deadline - monotonic()
            if remaining <= 0:
                return results, requests.Timeout()
            try:
                result = fetch(*args, timeout=remaining)
                if result:
                    results.append(result)
            except (requests.RequestException, ValueError) as exc:
                error = exc
        return results, error

    futures = [_POOL.submit(fetch, *args) for args in jobs]
    # Also cap batch time so slow providers do not tie up the request worker.
    _, pending = wait(futures, timeout=budget)
    for future in pending:
        future.cancel()
    error = requests.Timeout() if pending else None
    for future in futures:
        if future in pending:
            continue
        try:
            result = future.result()
            if result:
                results.append(result)
        except (requests.RequestException, ValueError) as exc:
            error = exc
    return results, error


def _similar_titles(
    name: str, kind: str, *, timeout: float | None = None
) -> list[tuple[str, str, str]]:
    c = settings.SIMILAR
    data = _fetch(
        c["TASTE_API_URL"],
        {
            "q": name,
            "type": kind,
            "limit": _PER_TYPE,
            "k": c["TASTE_API_KEY"],
            "info": 1,
            "verbose": 1,
        },
        headers=_TASTE_HEADERS,
        timeout=timeout,
    )
    if data.get("Error") or data.get("error"):
        raise requests.RequestException("TasteDive rejected the request")
    similar = data.get("Similar", data.get("similar"))
    if not isinstance(similar, dict):
        raise ValueError("Missing TasteDive recommendations")
    results = similar.get("Results", similar.get("results"))
    if not isinstance(results, list):
        raise ValueError("Invalid TasteDive results")

    # TasteDive can omit Type on individual results. Preserve the requested
    # category so OMDb can distinguish movies and series with the same title.
    omdb_type = "series" if kind == "show" else kind
    titles = []
    for item in results:
        if not isinstance(item, dict):
            continue
        title = _text(item.get("Name", item.get("name")))
        media = _text(item.get("Type", item.get("type"))).lower()
        if not title or (media and media != kind):
            continue
        titles.append((title, _web_url(item.get("yUrl", item.get("yurl"))), omdb_type))
        if len(titles) >= _PER_TYPE:
            break
    if results and not titles:
        raise ValueError("No valid TasteDive titles")
    return titles


def _count(value: str) -> int | None:
    digits = value.replace(",", "")
    # Avoid unbounded integer conversion for malformed vote or box-office totals.
    return int(digits) if digits.isdecimal() and len(digits) <= 15 else None


def _detail(
    title: str,
    link: str,
    kind: str | None,
    *,
    year: int | None = None,
    timeout: float | None = None,
) -> dict | None:
    c = settings.SIMILAR
    params = {"t": title, "r": "json", "apikey": c["OMDB_API_KEY"]}
    if kind:
        params["type"] = kind
    if year:
        params["y"] = year
    x = _fetch(c["OMDB_API_URL"], params, timeout=timeout)
    if x.get("Response") == "False":
        if _text(x.get("Error")).casefold().rstrip("!.") in {"movie not found", "series not found"}:
            return None
        raise requests.RequestException("OMDb rejected the request")
    if (
        x.get("Response") != "True"
        or not _text(x.get("Title"))
        or x.get("Type") not in ("movie", "series")
    ):
        raise ValueError("Invalid OMDb title")
    if kind and x["Type"] != kind:
        return None

    ratings = x.get("Ratings")
    rotten = next(
        (
            _text(r.get("Value"))
            for r in (ratings if isinstance(ratings, list) else [])
            if isinstance(r, dict) and r.get("Source") == "Rotten Tomatoes"
        ),
        None,
    )
    votes = _count(_text(x.get("imdbVotes"))) or 0
    gross = _count(_text(x.get("BoxOffice")).removeprefix("$"))
    rating = _text(x.get("imdbRating"))
    if not rating.replace(".", "", 1).isdecimal() or not 0 <= float(rating) <= 10:
        rating = "N/A"
    seasons = _text(x.get("totalSeasons"))
    genres = _text(x.get("Genre")).split(",")
    return {
        "title": _text(x["Title"]),
        "year": _text(x.get("Year")) or "—",
        "genres": [g.strip() for g in genres[:4] if g.strip() not in ("", "N/A")],
        "poster": _web_url(x.get("Poster")) or None,
        "imdb_rating": rating,
        "imdb_votes": f"{votes:,}" if votes else None,
        "imdb_votes_10k": round(votes / 10_000, 1),
        "rotten_tomatoes": rotten,
        "box_office_m": round(gross / 1_000_000, 1) if gross is not None else None,
        "type": x["Type"],
        "total_seasons": seasons if seasons.isdecimal() else None,
        "link": link,
    }


def _ranked(items: list[dict]) -> list[dict]:
    def sort_key(d):
        try:
            return (float(d["imdb_rating"]), float(d["imdb_votes_10k"]))
        except (ValueError, TypeError):
            return (0.0, 0.0)

    return sorted(items, key=sort_key, reverse=True)


def _catalog_detail(
    title: str, kind: str, year: int, *, timeout: float | None = None
) -> dict | None:
    # Only catalog entries are cached. Never put a visitor's query or API key in the cache.
    key = f"similar:pick:{kind}:{year}:{title.replace(' ', '_')}"
    item = cache.get(key)
    if item is None:
        item = _detail(title, "", kind, year=year, timeout=timeout)
        if item:
            cache.set(key, item, timeout=3600)
    return item


def _genre_matches(name: str) -> RecommendResult:
    # Resolve the user's title independently of the catalog, allowing both movies and TV.
    seed = _detail(name, "", None, timeout=min(settings.HTTP_TIMEOUT, 5))
    if not seed:
        return RecommendResult(query=name)
    picks = catalog.matches(seed["title"], seed["type"], seed["genres"])
    items, error = _batch(_catalog_detail, picks)
    # Check the actual OMDb genres in case a title or its metadata has changed.
    genres = set(seed["genres"])
    items = [
        item
        for item in items
        if item["title"].casefold() != seed["title"].casefold()
        and genres.intersection(item["genres"])
    ]
    if not items and error:
        raise error
    return RecommendResult(query=name, items=_ranked(items), genre_match=seed["title"])


def recommend(name: str) -> RecommendResult:
    if cache.get(_BLOCKED):
        return _genre_matches(name)

    groups, title_error = _batch(_similar_titles, [(name, "movie"), (name, "show")])
    if not groups and title_error:
        # Back off after a host-level rejection. Retry other failures on the next search.
        if (
            isinstance(title_error, requests.HTTPError)
            and title_error.response is not None
            and title_error.response.status_code == 403
        ):
            cache.set(_BLOCKED, True, timeout=180)
        return _genre_matches(name)

    unique = {}
    for group in groups:
        for title, link, kind in group:
            unique.setdefault((title.casefold(), kind), (title, link, kind))
    items, detail_error = _batch(_detail, unique.values())
    # Keep any usable recommendations even if other provider requests failed.
    error = detail_error or title_error
    if not items and error:
        raise error
    return RecommendResult(query=name, items=_ranked(items))


class IndexView(View):
    template_name = "similar/index.html"

    def get(self, request):
        return render(request, self.template_name, {"result": None, "configured": _configured()})

    def post(self, request):
        query = request.POST.get("search", "").strip()
        result: RecommendResult | None = None
        if query:
            if not _configured():
                result = RecommendResult(query=query, configured=False)
            else:
                try:
                    # Empty results are a successful "no matches" outcome, not an
                    # error — leave error=None so the template's empty state renders.
                    result = recommend(query)
                except ValueError:
                    result = RecommendResult(
                        query=query, error="Received an unexpected response from the service."
                    )
                except requests.RequestException:
                    result = RecommendResult(
                        query=query, error="The recommendation service is unavailable right now."
                    )
        return render(request, self.template_name, {"result": result, "configured": _configured()})
