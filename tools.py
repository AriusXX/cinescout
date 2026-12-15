"""TMDB API tools for CineScout.

Provides plain Python functions that query TMDB (The Movie Database) API v3.
Each tool returns a small dictionary trimmed to at most 5 items for the Gemini
agent to synthesize into a helpful answer.
"""

import os
from typing import Any
import requests

TMDB_BASE_URL = "https://api.themoviedb.org/3"

# Standard mapping of movie genre names to TMDB genre IDs
GENRE_MAP = {
    "action": 28,
    "adventure": 12,
    "animation": 16,
    "comedy": 35,
    "crime": 80,
    "documentary": 99,
    "drama": 18,
    "family": 10751,
    "fantasy": 14,
    "history": 36,
    "horror": 27,
    "music": 10402,
    "mystery": 9648,
    "romance": 10749,
    "sci-fi": 878,
    "science fiction": 878,
    "tv movie": 10770,
    "thriller": 53,
    "war": 10752,
    "western": 37,
}


# Helper function to send authenticated requests to the TMDB API v3
def _get_tmdb(endpoint: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    api_key = os.environ.get("TMDB_API_KEY", "").strip()
    if not api_key:
        return {"error": "Missing TMDB_API_KEY environment variable"}

    request_params = dict(params or {})
    headers = {"Accept": "application/json"}

    # Support both v3 API keys and v4 bearer tokens
    if api_key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {api_key}"
    else:
        request_params["api_key"] = api_key

    url = f"{TMDB_BASE_URL}{endpoint}"
    try:
        response = requests.get(url, params=request_params, headers=headers, timeout=10)
        if response.status_code != 200:
            try:
                err_json = response.json()
                msg = err_json.get("status_message", f"HTTP {response.status_code}")
            except Exception:
                msg = f"HTTP {response.status_code}"
            return {"error": f"TMDB API error: {msg}"}
        return response.json()
    except requests.RequestException as e:
        return {"error": f"Network error contacting TMDB: {str(e)}"}


# Search for movies by title and optional release year
def search_movies(query: str, year: int | None = None) -> dict[str, Any]:
    """Search for movies on TMDB by title with an optional release year.

    Args:
        query: Movie title or keywords to search for.
        year: Optional 4-digit release year (e.g. 2010).
    """
    if not query or not query.strip():
        return {"error": "Query string cannot be empty"}

    params: dict[str, Any] = {"query": query.strip()}
    if year:
        params["year"] = int(year)

    data = _get_tmdb("/search/movie", params=params)
    if "error" in data:
        return data

    raw_results = data.get("results", [])
    movies = []
    for item in raw_results[:5]:
        movies.append({
            "id": item.get("id"),
            "title": item.get("title"),
            "release_date": item.get("release_date"),
            "vote_average": item.get("vote_average"),
            "overview": item.get("overview", ""),
            "poster_path": item.get("poster_path"),
        })

    return {"movies": movies, "total_results": len(movies)}


# Retrieve full details including director and runtime for a specific movie ID
def get_movie_details(movie_id: int) -> dict[str, Any]:
    """Retrieve detailed metadata for a specific movie including director, runtime, genres, and tagline.

    Args:
        movie_id: The TMDB integer movie ID.
    """
    if not movie_id:
        return {"error": "Valid movie_id is required"}

    data = _get_tmdb(f"/movie/{movie_id}", params={"append_to_response": "credits"})
    if "error" in data:
        return data

    director = None
    for crew in data.get("credits", {}).get("crew", []):
        if crew.get("job") == "Director":
            director = crew.get("name")
            break

    genres = [g.get("name") for g in data.get("genres", []) if g.get("name")]

    return {
        "id": data.get("id"),
        "title": data.get("title"),
        "release_date": data.get("release_date"),
        "runtime": data.get("runtime"),
        "genres": genres,
        "tagline": data.get("tagline") or "",
        "overview": data.get("overview") or "",
        "director": director or "Unknown",
        "vote_average": data.get("vote_average"),
        "poster_path": data.get("poster_path"),
    }


# Get movie recommendations based on a given movie ID
def get_recommendations(movie_id: int) -> dict[str, Any]:
    """Get movie recommendations based on a given movie.

    Args:
        movie_id: The TMDB integer movie ID to base recommendations on.
    """
    if not movie_id:
        return {"error": "Valid movie_id is required"}

    data = _get_tmdb(f"/movie/{movie_id}/recommendations")
    if "error" in data:
        return data

    raw_results = data.get("results", [])
    recommendations = []
    for item in raw_results[:5]:
        recommendations.append({
            "id": item.get("id"),
            "title": item.get("title"),
            "release_date": item.get("release_date"),
            "vote_average": item.get("vote_average"),
            "overview": item.get("overview", ""),
            "poster_path": item.get("poster_path"),
        })

    return {"movie_id": movie_id, "recommendations": recommendations}


# Get trending movies for the day or week
def get_trending(time_window: str = "week") -> dict[str, Any]:
    """Get the current trending movies from TMDB.

    Args:
        time_window: Time window for trending movies ('day' or 'week'). Defaults to 'week'.
    """
    window = time_window.strip().lower() if time_window else "week"
    if window not in ("day", "week"):
        window = "week"

    data = _get_tmdb(f"/trending/movie/{window}")
    if "error" in data:
        return data

    raw_results = data.get("results", [])
    movies = []
    for item in raw_results[:5]:
        movies.append({
            "id": item.get("id"),
            "title": item.get("title"),
            "release_date": item.get("release_date"),
            "vote_average": item.get("vote_average"),
            "overview": item.get("overview", ""),
            "poster_path": item.get("poster_path"),
        })

    return {"time_window": window, "movies": movies}


# Get streaming, rental, and buy platforms in the US region
def get_watch_providers(movie_id: int) -> dict[str, Any]:
    """Get streaming, rental, and purchase availability in the United States for a movie.

    Args:
        movie_id: The TMDB integer movie ID.
    """
    if not movie_id:
        return {"error": "Valid movie_id is required"}

    data = _get_tmdb(f"/movie/{movie_id}/watch/providers")
    if "error" in data:
        return data

    results = data.get("results", {})
    us_data = results.get("US", {})

    flatrate = [p.get("provider_name") for p in us_data.get("flatrate", []) if p.get("provider_name")][:5]
    rent = [p.get("provider_name") for p in us_data.get("rent", []) if p.get("provider_name")][:5]
    buy = [p.get("provider_name") for p in us_data.get("buy", []) if p.get("provider_name")][:5]

    return {
        "movie_id": movie_id,
        "link": us_data.get("link", ""),
        "flatrate": flatrate,
        "rent": rent,
        "buy": buy,
    }


# Discover movies with custom multi-attribute filters
def discover_movies(
    genre: str | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    max_runtime: int | None = None,
    min_rating: float | None = None,
) -> dict[str, Any]:
    """Discover movies matching genre, year range, maximum runtime, and minimum user rating.

    Args:
        genre: Genre name (e.g. 'Action', 'Comedy', 'Sci-Fi', 'Horror', 'Drama').
        year_min: Earliest release year (e.g. 1990).
        year_max: Latest release year (e.g. 1999).
        max_runtime: Maximum runtime in minutes (e.g. 100).
        min_rating: Minimum average user rating out of 10 (e.g. 7.5).
    """
    params: dict[str, Any] = {"sort_by": "popularity.desc"}

    applied_genre = None
    if genre:
        clean_genre = genre.strip().lower()
        if clean_genre in GENRE_MAP:
            params["with_genres"] = GENRE_MAP[clean_genre]
            applied_genre = genre
        elif clean_genre.isdigit():
            params["with_genres"] = clean_genre
            applied_genre = genre

    if year_min is not None:
        params["primary_release_date.gte"] = f"{int(year_min)}-01-01"
    if year_max is not None:
        params["primary_release_date.lte"] = f"{int(year_max)}-12-31"
    if max_runtime is not None:
        params["with_runtime.lte"] = int(max_runtime)
    if min_rating is not None:
        params["vote_average.gte"] = float(min_rating)
        params["vote_count.gte"] = 100

    data = _get_tmdb("/discover/movie", params=params)
    if "error" in data:
        return data

    raw_results = data.get("results", [])
    movies = []
    for item in raw_results[:5]:
        movies.append({
            "id": item.get("id"),
            "title": item.get("title"),
            "release_date": item.get("release_date"),
            "vote_average": item.get("vote_average"),
            "overview": item.get("overview", ""),
            "poster_path": item.get("poster_path"),
        })

    return {
        "filters": {
            "genre": applied_genre,
            "year_min": year_min,
            "year_max": year_max,
            "max_runtime": max_runtime,
            "min_rating": min_rating,
        },
        "movies": movies,
    }


# Registry of all available tools mapped by their function name
TOOLS = {
    "search_movies": search_movies,
    "get_movie_details": get_movie_details,
    "get_recommendations": get_recommendations,
    "get_trending": get_trending,
    "get_watch_providers": get_watch_providers,
    "discover_movies": discover_movies,
}
