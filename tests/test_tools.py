"""Unit tests for CineScout TMDB tools with requests mocked."""

import os
from unittest.mock import MagicMock, patch
import requests

from tools import (
    GENRE_MAP,
    TOOLS,
    _get_tmdb,
    discover_movies,
    get_movie_details,
    get_recommendations,
    get_trending,
    get_watch_providers,
    search_movies,
)


def _mock_response(json_data, status_code=200):
    """Helper to build a mock requests.Response object."""
    mock = MagicMock(spec=requests.Response)
    mock.status_code = status_code
    mock.json.return_value = json_data
    return mock


class TestGetTMDBHelper:
    """Tests for internal _get_tmdb helper."""

    def test_missing_api_key(self, monkeypatch):
        monkeypatch.delenv("TMDB_API_KEY", raising=False)
        result = _get_tmdb("/test")
        assert "error" in result
        assert "Missing TMDB_API_KEY" in result["error"]

    @patch("requests.get")
    def test_http_error_response(self, mock_get):
        mock_get.return_value = _mock_response({"status_message": "Invalid API key"}, status_code=401)
        result = _get_tmdb("/test")
        assert "error" in result
        assert "Invalid API key" in result["error"]

    @patch("requests.get")
    def test_network_timeout(self, mock_get):
        mock_get.side_effect = requests.Timeout("Connection timed out")
        result = _get_tmdb("/test")
        assert "error" in result
        assert "Network error" in result["error"]

    @patch("requests.get")
    def test_bearer_token_authorization(self, mock_get, monkeypatch):
        monkeypatch.setenv("TMDB_API_KEY", "eyJhbGciOiJIUzI1NiJ9.test")
        mock_get.return_value = _mock_response({"status": "ok"})
        _get_tmdb("/test")
        call_kwargs = mock_get.call_args[1]
        assert "Authorization" in call_kwargs["headers"]
        assert call_kwargs["headers"]["Authorization"] == "Bearer eyJhbGciOiJIUzI1NiJ9.test"


class TestSearchMovies:
    """Tests for search_movies tool."""

    def test_empty_query(self):
        result = search_movies("")
        assert "error" in result

    @patch("requests.get")
    def test_search_success_and_trimming(self, mock_get):
        fake_results = [
            {"id": i, "title": f"Movie {i}", "release_date": "2020-01-01", "vote_average": 7.5, "overview": f"Plot {i}"}
            for i in range(10)
        ]
        mock_get.return_value = _mock_response({"results": fake_results})

        result = search_movies("Inception", year=2010)
        assert "error" not in result
        assert len(result["movies"]) == 5
        assert result["total_results"] == 5
        assert result["movies"][0]["title"] == "Movie 0"

        # Check request query params
        params = mock_get.call_args[1]["params"]
        assert params["query"] == "Inception"
        assert params["year"] == 2010


class TestGetMovieDetails:
    """Tests for get_movie_details tool."""

    def test_invalid_id(self):
        result = get_movie_details(0)
        assert "error" in result

    @patch("requests.get")
    def test_details_with_director_and_genres(self, mock_get):
        mock_data = {
            "id": 27205,
            "title": "Inception",
            "release_date": "2010-07-15",
            "runtime": 148,
            "genres": [{"id": 28, "name": "Action"}, {"id": 878, "name": "Sci-Fi"}],
            "tagline": "Your mind is the scene of the crime.",
            "overview": "A thief steals corporate secrets through dream-sharing technology.",
            "vote_average": 8.4,
            "credits": {
                "crew": [
                    {"name": "Christopher Nolan", "job": "Director"},
                    {"name": "Hans Zimmer", "job": "Original Music Composer"},
                ]
            },
        }
        mock_get.return_value = _mock_response(mock_data)

        result = get_movie_details(27205)
        assert "error" not in result
        assert result["id"] == 27205
        assert result["title"] == "Inception"
        assert result["director"] == "Christopher Nolan"
        assert result["runtime"] == 148
        assert result["genres"] == ["Action", "Sci-Fi"]
        assert result["tagline"] == "Your mind is the scene of the crime."

    @patch("requests.get")
    def test_details_missing_director(self, mock_get):
        mock_get.return_value = _mock_response({"id": 1, "title": "No Director", "credits": {"crew": []}})
        result = get_movie_details(1)
        assert result["director"] == "Unknown"


class TestGetRecommendations:
    """Tests for get_recommendations tool."""

    def test_invalid_id(self):
        result = get_recommendations(0)
        assert "error" in result

    @patch("requests.get")
    def test_recommendations_trimmed_to_five(self, mock_get):
        fake_recs = [
            {"id": i, "title": f"Rec {i}", "release_date": "2021-01-01", "vote_average": 8.0, "overview": "Rec overview"}
            for i in range(8)
        ]
        mock_get.return_value = _mock_response({"results": fake_recs})

        result = get_recommendations(27205)
        assert "error" not in result
        assert result["movie_id"] == 27205
        assert len(result["recommendations"]) == 5
        assert result["recommendations"][0]["title"] == "Rec 0"


class TestGetTrending:
    """Tests for get_trending tool."""

    @patch("requests.get")
    def test_trending_week_and_day(self, mock_get):
        mock_get.return_value = _mock_response({"results": [{"id": 100, "title": "Trending Movie"}]})

        res_day = get_trending("day")
        assert res_day["time_window"] == "day"
        assert len(res_day["movies"]) == 1

        res_invalid = get_trending("monthly")
        assert res_invalid["time_window"] == "week"


class TestGetWatchProviders:
    """Tests for get_watch_providers tool."""

    def test_invalid_id(self):
        result = get_watch_providers(0)
        assert "error" in result

    @patch("requests.get")
    def test_us_watch_providers(self, mock_get):
        mock_data = {
            "results": {
                "US": {
                    "link": "https://tmdb.org/watch",
                    "flatrate": [{"provider_name": "Max"}, {"provider_name": "Netflix"}],
                    "rent": [{"provider_name": "Apple TV"}, {"provider_name": "Amazon Video"}],
                    "buy": [{"provider_name": "Apple TV"}],
                }
            }
        }
        mock_get.return_value = _mock_response(mock_data)

        result = get_watch_providers(27205)
        assert "error" not in result
        assert result["movie_id"] == 27205
        assert result["link"] == "https://tmdb.org/watch"
        assert result["flatrate"] == ["Max", "Netflix"]
        assert result["rent"] == ["Apple TV", "Amazon Video"]
        assert result["buy"] == ["Apple TV"]

    @patch("requests.get")
    def test_missing_us_providers(self, mock_get):
        mock_get.return_value = _mock_response({"results": {}})
        result = get_watch_providers(9999)
        assert result["flatrate"] == []
        assert result["rent"] == []
        assert result["buy"] == []


class TestDiscoverMovies:
    """Tests for discover_movies tool."""

    @patch("requests.get")
    def test_genre_and_filters_mapping(self, mock_get):
        mock_get.return_value = _mock_response({
            "results": [
                {"id": 603, "title": "The Matrix", "release_date": "1999-03-30", "vote_average": 8.2, "overview": "Sci-fi classic"}
            ]
        })

        result = discover_movies(genre="Sci-Fi", year_min=1990, year_max=1999, max_runtime=140, min_rating=8.0)
        assert "error" not in result
        assert len(result["movies"]) == 1
        assert result["movies"][0]["title"] == "The Matrix"

        params = mock_get.call_args[1]["params"]
        assert params["with_genres"] == GENRE_MAP["sci-fi"]
        assert params["primary_release_date.gte"] == "1990-01-01"
        assert params["primary_release_date.lte"] == "1999-12-31"
        assert params["with_runtime.lte"] == 140
        assert params["vote_average.gte"] == 8.0
        assert params["vote_count.gte"] == 100


class TestToolsRegistry:
    """Verifies all required tools are registered."""

    def test_all_tools_present(self):
        expected_tools = [
            "search_movies",
            "get_movie_details",
            "get_recommendations",
            "get_trending",
            "get_watch_providers",
            "discover_movies",
        ]
        for name in expected_tools:
            assert name in TOOLS
            assert callable(TOOLS[name])
