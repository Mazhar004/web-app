"""Tests for Similar — movie / TV recommendations ranked by IMDb signal.

Coverage:

* not-configured degradation (GET + POST render, zero network);
* the happy path: POST → ranked items, driven by mocked TASTE (similar titles)
  and OMDB (per-title details) responses, asserting the IMDb-rating ordering;
* OMDB ``Response: "False"`` and an empty TASTE list → friendly empty / error;
* a network error from the TASTE call → ``result.error``.

Outbound HTTP is matched precisely with ``responses`` query matchers so each
title maps to its own OMDB payload regardless of call order. No real network.
"""

from __future__ import annotations

import pytest
import requests
import responses
from django.urls import reverse
from responses import matchers

from apps.similar.views import RecommendResult


def taste_payload(*names_and_urls: tuple[str, str]) -> dict:
    """Build a TASTE 'similar titles' response from (name, yUrl) pairs."""
    return {"Similar": {"Results": [{"Name": name, "yUrl": url} for name, url in names_and_urls]}}


def omdb_movie(
    title,
    *,
    year="2010",
    imdb_rating="8.0",
    imdb_votes="1,000,000",
    genre="Action, Sci-Fi",
    rotten=None,
    box_office="$829,895,144",
    poster="https://img.test/p.jpg",
    type_="movie",
    total_seasons=None,
):
    """Build a realistic OMDB detail payload for one title."""
    payload = {
        "Response": "True",
        "Title": title,
        "Year": year,
        "Genre": genre,
        "imdbRating": imdb_rating,
        "imdbVotes": imdb_votes,
        "Type": type_,
        "Poster": poster,
        "Ratings": [],
    }
    if rotten is not None:
        payload["Ratings"].append({"Source": "Rotten Tomatoes", "Value": rotten})
    if box_office is not None:
        payload["BoxOffice"] = box_office
    if total_seasons is not None:
        payload["totalSeasons"] = total_seasons
    return payload


def register_omdb(cfg, title, payload):
    """Register an OMDB GET keyed to a specific title (?t=<title>)."""
    responses.add(
        responses.GET,
        cfg["OMDB_API_URL"],
        json=payload,
        status=200,
        match=[matchers.query_param_matcher({"t": title}, strict_match=False)],
    )


# --------------------------------------------------------------------------- #
# RecommendResult dataclass contract
# --------------------------------------------------------------------------- #
class TestRecommendResult:
    def test_ok_true_with_items_and_no_error(self):
        assert RecommendResult(query="x", items=[{"title": "A"}]).ok is True

    def test_ok_false_when_empty(self):
        assert RecommendResult(query="x", items=[]).ok is False

    def test_ok_false_when_error(self):
        assert RecommendResult(query="x", items=[{"title": "A"}], error="boom").ok is False


# --------------------------------------------------------------------------- #
# Not configured
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestNotConfigured:
    @responses.activate
    def test_get_renders_200_configured_false(self, client, unconfigured_apps):
        resp = client.get(reverse("similar:index"))
        assert resp.status_code == 200
        assert resp.context["configured"] is False
        assert resp.context["result"] is None
        assert len(responses.calls) == 0

    @responses.activate
    def test_post_when_unconfigured_yields_configured_false_result(self, client, unconfigured_apps):
        resp = client.post(reverse("similar:index"), {"search": "Inception"})
        assert resp.status_code == 200
        assert resp.context["configured"] is False
        result = resp.context["result"]
        assert result is not None
        assert result.configured is False
        assert result.ok is False
        # Unconfigured branch never calls out.
        assert len(responses.calls) == 0


# --------------------------------------------------------------------------- #
# Happy path: ranked recommendations
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestRecommendSuccess:
    @responses.activate
    def test_post_returns_items_ranked_by_imdb_rating(self, client, similar_configured):
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            json=taste_payload(
                ("The Dark Knight", "http://y/1"),
                ("Interstellar", "http://y/2"),
                ("Tenet", "http://y/3"),
            ),
            status=200,
        )
        # Deliberately out of rank order to prove the view sorts by rating desc.
        register_omdb(cfg, "The Dark Knight", omdb_movie("The Dark Knight", imdb_rating="9.0"))
        register_omdb(cfg, "Interstellar", omdb_movie("Interstellar", imdb_rating="8.6"))
        register_omdb(cfg, "Tenet", omdb_movie("Tenet", imdb_rating="7.3"))

        resp = client.post(reverse("similar:index"), {"search": "Inception"})
        assert resp.status_code == 200
        result = resp.context["result"]
        assert result.ok is True
        assert result.error is None

        titles = [item["title"] for item in result.items]
        assert titles == ["The Dark Knight", "Interstellar", "Tenet"]

    @responses.activate
    def test_parsed_detail_fields(self, client, similar_configured):
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            json=taste_payload(("Interstellar", "http://y/2")),
            status=200,
        )
        register_omdb(
            cfg,
            "Interstellar",
            omdb_movie(
                "Interstellar",
                year="2014",
                imdb_rating="8.6",
                imdb_votes="2,000,000",
                genre="Adventure, Drama, Sci-Fi",
                rotten="73%",
                box_office="$188,020,017",
                type_="movie",
            ),
        )

        resp = client.post(reverse("similar:index"), {"search": "Inception"})
        item = resp.context["result"].items[0]
        assert item["title"] == "Interstellar"
        assert item["year"] == "2014"
        assert item["imdb_rating"] == "8.6"
        assert item["imdb_votes_10k"] == 200.0  # 2,000,000 / 10,000
        assert item["rotten_tomatoes"] == "73%"
        assert item["box_office_m"] == 188.0  # 188,020,017 / 1e6, rounded
        assert item["genres"] == ["Adventure", "Drama", "Sci-Fi"]
        assert item["link"] == "http://y/2"
        assert item["poster"] == "https://img.test/p.jpg"

    @responses.activate
    def test_tv_series_carries_total_seasons(self, client, similar_configured):
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            json=taste_payload(("Breaking Bad", "http://y/bb")),
            status=200,
        )
        register_omdb(
            cfg,
            "Breaking Bad",
            omdb_movie(
                "Breaking Bad",
                type_="series",
                total_seasons="5",
                box_office=None,
                imdb_rating="9.5",
            ),
        )
        resp = client.post(reverse("similar:index"), {"search": "Better Call Saul"})
        item = resp.context["result"].items[0]
        assert item["type"] == "series"
        assert item["total_seasons"] == "5"
        assert item["box_office_m"] is None

    @responses.activate
    def test_duplicate_titles_are_deduped(self, client, similar_configured):
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            json=taste_payload(
                ("Tenet", "http://y/1"),
                ("Tenet", "http://y/1-dup"),
            ),
            status=200,
        )
        register_omdb(cfg, "Tenet", omdb_movie("Tenet", imdb_rating="7.3"))

        resp = client.post(reverse("similar:index"), {"search": "Inception"})
        items = resp.context["result"].items
        assert [i["title"] for i in items] == ["Tenet"]

    @responses.activate
    def test_taste_called_with_query_and_key(self, client, similar_configured):
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            json=taste_payload(("Tenet", "http://y/1")),
            status=200,
        )
        register_omdb(cfg, "Tenet", omdb_movie("Tenet"))
        client.post(reverse("similar:index"), {"search": "Inception"})

        taste_call = responses.calls[0].request
        assert cfg["TASTE_API_URL"] in taste_call.url
        assert "q=Inception" in taste_call.url
        assert "k=test-taste-key" in taste_call.url


# --------------------------------------------------------------------------- #
# Empty / error states
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
class TestEmptyAndErrors:
    @responses.activate
    def test_empty_taste_list_friendly_empty(self, client, similar_configured):
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            json={"Similar": {"Results": []}},
            status=200,
        )
        resp = client.post(reverse("similar:index"), {"search": "Nonexistent Film"})
        result = resp.context["result"]
        assert result.ok is False
        assert result.items == []
        # Empty results are a successful "no matches" outcome, not an error —
        # the template renders its friendly empty state, not the error card.
        assert result.error is None

    @responses.activate
    def test_omdb_response_false_drops_title(self, client, similar_configured):
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            json=taste_payload(
                ("Ghost Title", "http://y/ghost"),
                ("Tenet", "http://y/real"),
            ),
            status=200,
        )
        # Ghost Title is unknown to OMDB → Response False → excluded.
        register_omdb(cfg, "Ghost Title", {"Response": "False", "Error": "Movie not found!"})
        register_omdb(cfg, "Tenet", omdb_movie("Tenet", imdb_rating="7.3"))

        resp = client.post(reverse("similar:index"), {"search": "Inception"})
        result = resp.context["result"]
        assert [i["title"] for i in result.items] == ["Tenet"]
        assert result.ok is True

    @responses.activate
    def test_all_omdb_false_yields_empty(self, client, similar_configured):
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            json=taste_payload(("Ghost", "http://y/g")),
            status=200,
        )
        register_omdb(cfg, "Ghost", {"Response": "False", "Error": "Movie not found!"})

        resp = client.post(reverse("similar:index"), {"search": "Inception"})
        result = resp.context["result"]
        assert result.items == []
        assert result.ok is False
        # No matches is a clean empty state (error stays None), not a failure.
        assert result.error is None

    @responses.activate
    def test_taste_network_error_sets_result_error(self, client, similar_configured):
        cfg = similar_configured
        # A 500 from the TASTE endpoint -> raise_for_status -> RequestException.
        responses.add(responses.GET, cfg["TASTE_API_URL"], status=500)

        resp = client.post(reverse("similar:index"), {"search": "Inception"})
        assert resp.status_code == 200
        result = resp.context["result"]
        assert result.ok is False
        assert result.error is not None
        assert "unavailable" in result.error.lower()

    @responses.activate
    def test_taste_connection_error_sets_result_error(self, client, similar_configured):
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            body=requests.exceptions.ConnectionError("boom"),
        )
        resp = client.post(reverse("similar:index"), {"search": "Inception"})
        result = resp.context["result"]
        assert result.ok is False
        assert result.error is not None

    @responses.activate
    def test_omdb_failure_is_skipped_not_fatal(self, client, similar_configured):
        """If one OMDB call fails, that title is dropped but others survive."""
        cfg = similar_configured
        responses.add(
            responses.GET,
            cfg["TASTE_API_URL"],
            json=taste_payload(
                ("Flaky", "http://y/f"),
                ("Tenet", "http://y/t"),
            ),
            status=200,
        )
        responses.add(
            responses.GET,
            cfg["OMDB_API_URL"],
            match=[matchers.query_param_matcher({"t": "Flaky"}, strict_match=False)],
            body=requests.exceptions.ConnectionError("omdb down"),
        )
        register_omdb(cfg, "Tenet", omdb_movie("Tenet", imdb_rating="7.3"))

        resp = client.post(reverse("similar:index"), {"search": "Inception"})
        result = resp.context["result"]
        assert [i["title"] for i in result.items] == ["Tenet"]

    @responses.activate
    def test_empty_query_no_result_no_network(self, client, similar_configured):
        resp = client.post(reverse("similar:index"), {"search": "   "})
        assert resp.status_code == 200
        assert resp.context["result"] is None
        assert len(responses.calls) == 0
