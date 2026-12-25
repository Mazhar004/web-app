"""Discover related works through MediaWiki and verify their identities with OMDb."""

import re
from dataclasses import dataclass
from time import monotonic

import requests
from django.core.cache import cache

_API = "https://en.wikipedia.org/w/api.php"
_HEADERS = {
    "User-Agent": "MazharApps-Similar/1.1 (https://prince004.pythonanywhere.com/similar/; https://github.com/Mazhar004/web-app)",
    "Accept": "application/json",
}
_TEMPLATES = {"movie": "Infobox film", "series": "Infobox television"}
_IMDB_LINK = re.compile(r"https://www\.imdb\.com/title/(tt[0-9]{7,10})/?(?:\?.*)?")
# Directors and writers are compared separately so they do not count twice.
_TOPIC = re.compile(r"\b(?:about|based on|featuring)\b", re.I)


@dataclass(frozen=True)
class Candidate:
    imdb_id: str
    kind: str
    rank: int
    topics: tuple[str, ...]

    @property
    def source_work(self):
        # A named literary source is stronger evidence than a broad subject category.
        for topic in self.topics:
            source = topic.removeprefix("Works based on ")
            if source != topic and source[:1].isupper():
                return source
        return ""


def _records(page, key):
    rows = page.get(key)
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _pages(session, deadline, **params):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise requests.Timeout()
    r = session.get(
        _API,
        params={"action": "query", "format": "json", "formatversion": 2, **params},
        timeout=min(remaining, 5),
    )
    r.raise_for_status()
    data = r.json()
    if not isinstance(data, dict) or "error" in data:
        raise requests.RequestException("Wikipedia search unavailable")
    query = data.get("query", {})
    if not isinstance(query, dict) or not isinstance(query.get("pages", []), list):
        raise ValueError("Invalid article results")
    return [page for page in query.get("pages", []) if isinstance(page, dict)]


def _article(session, seed, deadline):
    # Reverse-lookup by the exact IMDb link. Exclude episode guides, awards and soundtracks
    # that also reference the same IMDb ID but lack the correct infobox.
    pages = _pages(
        session,
        deadline,
        generator="exturlusage",
        geunamespace=0,
        geulimit=50,
        geuprotocol="https",
        geuquery=f"www.imdb.com/title/{seed['imdb_id']}/",
        prop="templates|categories",
        tltemplates="Template:" + _TEMPLATES[seed["type"]],
        tllimit="max",
        clshow="!hidden",
        cllimit="max",
    )
    articles = [p for p in pages if _records(p, "templates") and isinstance(p.get("title"), str)]
    for page in articles:
        if page["title"].split(" (")[0].casefold() == seed["title"].casefold():
            return page
    return articles[0] if len(articles) == 1 else None


def _search(session, article, kind, deadline):
    title = article["title"].replace(" ", "_").replace('"', "_")
    topics = [
        c["title"]
        for c in _records(article, "categories")
        if isinstance(c.get("title"), str) and _TOPIC.search(c["title"])
    ][:20]
    # Fetch candidate IDs and shared topics in the same call as the full-text search.
    params = {}
    if topics:
        params = {"clcategories": "|".join(topics), "cllimit": "max"}
    pages = _pages(
        session,
        deadline,
        generator="search",
        gsrnamespace=0,
        gsrlimit=20,
        gsrsearch=f'morelikethis:"{title}" hastemplate:"{_TEMPLATES[kind]}"',
        prop="extlinks|categories" if topics else "extlinks",
        elquery="www.imdb.com/title/",
        elprotocol="https",
        ellimit="max",
        **params,
    )
    picks = []
    for page in pages:
        rank = page.get("index")
        if not isinstance(rank, int) or rank <= 0:
            continue
        ids = {
            match[1]
            for link in _records(page, "extlinks")
            if (match := _IMDB_LINK.fullmatch(str(link.get("url", ""))))
        }
        # An article can also link to a remake, sequel or source work.
        if len(ids) == 1:
            shared = tuple(
                c["title"].removeprefix("Category:")
                for c in _records(page, "categories")
                if c.get("title") in topics
            )
            picks.append(Candidate(ids.pop(), kind, rank, shared))
    # A shared subject can promote an article a few places, never a whole page.
    return sorted(picks, key=lambda p: (not p.source_work, p.rank - 4 * min(len(p.topics), 2)))


def candidates(seed, deadline):
    """Keep searches serial for Wikimedia, including on multi-threaded hosts."""
    imdb_id = seed["imdb_id"]
    if not re.fullmatch(r"tt[0-9]{7,10}", imdb_id):
        raise ValueError("Missing IMDb ID")
    key = f"similar:articles:{imdb_id}"
    cached = cache.get(key)
    if cached is not None:
        return cached

    with requests.Session() as session:
        session.headers.update(_HEADERS)
        article = _article(session, seed, deadline)
        if not article:
            return []
        kind = seed["type"]
        other = "series" if kind == "movie" else "movie"
        same = _search(session, article, kind, deadline)
        complete = True
        try:
            cross = _search(session, article, other, deadline)
        except (requests.RequestException, ValueError):
            if not same:
                raise
            complete = False
            cross = []

    # Prefer the requested medium. Reserve some capacity for closely related adaptations.
    unique = {}
    for pick in same[:4] + cross[:2] + same[4:] + cross[2:]:
        if pick.imdb_id != imdb_id:
            unique.setdefault(pick.imdb_id, pick)
    picks = list(unique.values())[:9]
    if picks and complete:
        cache.set(key, picks, timeout=3600)
    return picks


def _names(values):
    return {s.strip() for s in values.split(",") if s.strip() not in ("", "N/A")}


def rank(seed, items, picks=None):
    """Check provider relevance against the original work's OMDb metadata."""
    by_id = {p.imdb_id: p for p in picks or []}
    positions = {"movie": 0, "series": 0}
    ranked = []
    for item in items:
        kind = item["type"]
        if seed["imdb_id"] and item["imdb_id"] == seed["imdb_id"]:
            continue
        if picks is None:
            # TasteDive returns a separate ranked list for each format.
            positions[kind] += 1
            pick = Candidate(item["imdb_id"], kind, positions[kind], ())
        else:
            pick = by_id.get(item["imdb_id"])
            if not pick or kind != pick.kind:
                continue
        shared = set(seed["genres"]) & set(item["genres"])
        genre_overlap = len(shared) / max(1, len(set(seed["genres"]) | set(item["genres"])))
        creators = _names(seed["creators"]) & _names(item["creators"])
        actors = _names(seed["actors"]) & _names(item["actors"])
        same_type = item["type"] == seed["type"]
        # A single broad genre or incidental topic is common across unrelated works.
        # Allow a top article with multiple shared themes even if genre labels differ.
        strong_genres = len(shared) >= 2
        strong_themes = len(pick.topics) >= 2 and pick.rank <= 6
        shared_credits = bool(creators and (shared or actors))
        if not (
            pick.source_work
            or shared_credits
            or (same_type and (strong_genres or strong_themes))
            or (strong_genres and (actors or strong_themes))
            or (same_type and shared and actors and pick.rank <= 3)
        ):
            continue

        # Diminishing weight for lower positions in each provider's search.
        score = 3 / (pick.rank + 2) + 0.35 * same_type
        score += 1.6 * genre_overlap
        score += 0.35 * min(2, len(pick.topics)) + 1.2 * bool(pick.source_work)
        score += 0.6 * bool(creators) + 0.35 * min(2, len(actors))
        if pick.source_work:
            item["reason"] = f"Same source material · {pick.source_work}"
        elif creators:
            item["reason"] = f"Shared writer or director · {min(creators)}"
        elif strong_themes:
            item["reason"] = f"Shared theme · {min(pick.topics, key=len)}"
        elif actors:
            item["reason"] = f"Shared cast · {min(actors)}"
        elif shared:
            item["reason"] = "Shared genres · " + ", ".join(sorted(shared))
        ranked.append((score, pick.rank, item))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    return [item for _, _, item in ranked[:8]]
