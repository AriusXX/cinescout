# CineScout Specification (SPEC.md)

## 1. Overview & Purpose

**CineScout** is a conversational web application deployed on Google Cloud Run that helps users discover movies, explore details, and find where to stream them. A conversational Gemini agent uses custom Python tools calling The Movie Database (TMDB) API v3 to answer user questions with accurate, real-time movie data.

Every file is structured for clarity, plain Python readability, and modularity:
- The server remains stateless; conversation history is maintained on the client.
- The agent loop executes tool calls manually (up to a hard cap of 6 steps).
- Every tool call returns a trimmed summary dictionary, and an execution trace is rendered on the client UI for full transparency.

---

## 2. Environment Variables

The application requires the following environment variables:

| Variable | Required | Default | Description |
|---|---|---|---|
| `GEMINI_API_KEY` | Yes | — | Google Gemini API key for `google-genai` SDK |
| `TMDB_API_KEY` | Yes | — | TMDB API v3 read key / auth token |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Gemini model name |
| `PORT` | No | `8080` | Port for Flask / Gunicorn |

If `GEMINI_API_KEY` or `TMDB_API_KEY` is missing when `/api/chat` is invoked, the endpoint immediately returns HTTP 500 with a clear error payload specifying the missing variable name without leaking values.

---

## 3. Application Layout

```
final/
├── SPEC.md               # This specification
├── requirements.txt      # flask, gunicorn, google-genai, requests, pytest
├── Dockerfile            # Python 3.12-slim container with gunicorn
├── .dockerignore         # Excludes .env, tests, git, cache
├── .gitignore            # Excludes .env, __pycache__, .pytest_cache
├── .env.example          # Template for required environment variables
├── app.py                # HTTP routes: GET /, POST /api/chat, GET /health
├── agent.py              # Gemini agent loop and manual tool calling logic
├── tools.py              # TMDB API tool definitions and TOOLS registry
├── templates/
│   └── index.html        # Clean, modern single-page chat interface
├── static/
│   ├── app.js            # Frontend logic (chat history, trace rendering)
│   └── style.css         # Minimal responsive styles
└── tests/
    ├── conftest.py       # Fixtures and mock data
    ├── test_app.py       # Route tests (/health, /api/chat error handling)
    ├── test_tools.py     # Unit tests for each tool with mocked requests
    └── test_agent.py     # Agent loop tests with mocked Gemini client
```

---

## 4. HTTP Routes

### `GET /`
- **Purpose:** Serves the main user interface.
- **Response:** Renders `templates/index.html`.

### `GET /health`
- **Purpose:** Health check for container orchestrators (Cloud Run).
- **Behavior:** Returns `{"status": "ok"}` immediately with HTTP 200 without calling any external APIs.

### `POST /api/chat`
- **Purpose:** Processes a user prompt and returns the agent's response along with the tool execution trace.
- **Request Body (JSON):**
  ```json
  {
    "message": "Find a good comedy from the 1990s under 100 minutes.",
    "history": [
      {"role": "user", "content": "Hi!"},
      {"role": "assistant", "content": "Hello! How can I help you find a movie today?"}
    ]
  }
  ```
- **Response Body (JSON - HTTP 200):**
  ```json
  {
    "answer": "Here are a few great 90s comedies under 100 minutes: ...",
    "trace": [
      {
        "tool": "discover_movies",
        "args": {"genre": "Comedy", "year_min": 1990, "year_max": 1999, "max_runtime": 100},
        "result_preview": "Found 5 movies: Groundhog Day, Liar Liar, Office Space, Rushmore, Clueless"
      }
    ]
  }
  ```
- **Error Responses:**
  - HTTP 400: `{"error": "Missing message in request"}`
  - HTTP 500: `{"error": "Missing required environment variable: TMDB_API_KEY"}`

---

## 5. Tool Specifications (`tools.py`)

All outbound HTTP calls to TMDB use a **10-second timeout** (`requests.get(..., timeout=10)`).
Responses are pruned to at most **5 items** and include only the fields necessary for the answer.
If an external API call fails, tools return `{"error": "<clean message>"}` rather than raising an uncaught exception.

### 5.1 `search_movies`
- **Purpose:** Search for movies by title and optional release year.
- **TMDB API Endpoint:** `GET https://api.themoviedb.org/3/search/movie`
- **Arguments:**
  - `query` (`str`, required): The movie title or keyword to search for.
  - `year` (`int | None`, optional): Specific release year to filter results.
- **Output:**
  ```json
  {
    "movies": [
      {
        "id": 27205,
        "title": "Inception",
        "release_date": "2010-07-15",
        "overview": "Cobb, a skilled thief...",
        "vote_average": 8.4,
        "vote_count": 35000
      }
    ],
    "total_results": 1
  }
  ```

### 5.2 `get_movie_details`
- **Purpose:** Retrieve comprehensive details for a specific movie by its TMDB ID, including runtime, genres, tagline, and director.
- **TMDB API Endpoint:** `GET https://api.themoviedb.org/3/movie/{movie_id}?append_to_response=credits`
- **Arguments:**
  - `movie_id` (`int`, required): The TMDB movie ID.
- **Output:**
  ```json
  {
    "id": 27205,
    "title": "Inception",
    "release_date": "2010-07-15",
    "runtime": 148,
    "genres": ["Action", "Science Fiction", "Adventure"],
    "tagline": "Your mind is the scene of the crime.",
    "overview": "Cobb, a skilled thief...",
    "director": "Christopher Nolan",
    "vote_average": 8.4
  }
  ```

### 5.3 `get_recommendations`
- **Purpose:** Get recommended or similar movies based on a specific movie ID.
- **TMDB API Endpoint:** `GET https://api.themoviedb.org/3/movie/{movie_id}/recommendations`
- **Arguments:**
  - `movie_id` (`int`, required): The TMDB movie ID.
- **Output (top 5 results):**
  ```json
  {
    "movie_id": 27205,
    "recommendations": [
      {
        "id": 157336,
        "title": "Interstellar",
        "release_date": "2014-11-05",
        "vote_average": 8.4,
        "overview": "The adventures of a group of explorers..."
      }
    ]
  }
  ```

### 5.4 `get_trending`
- **Purpose:** Fetch top trending movies over a time window (`day` or `week`).
- **TMDB API Endpoint:** `GET https://api.themoviedb.org/3/trending/movie/{time_window}`
- **Arguments:**
  - `time_window` (`str`, optional, default `"week"`): Period of trending movies (`"day"` or `"week"`).
- **Output (top 5 results):**
  ```json
  {
    "time_window": "week",
    "movies": [
      {
        "id": 533535,
        "title": "Deadpool & Wolverine",
        "release_date": "2024-07-24",
        "vote_average": 7.7,
        "overview": "A listless Wade Wilson toils in civilian life..."
      }
    ]
  }
  ```

### 5.5 `get_watch_providers`
- **Purpose:** Retrieve official streaming, rental, and purchase platforms available in the United States (`US` region) for a movie.
- **TMDB API Endpoint:** `GET https://api.themoviedb.org/3/movie/{movie_id}/watch/providers`
- **Arguments:**
  - `movie_id` (`int`, required): The TMDB movie ID.
- **Output (US region only):**
  ```json
  {
    "movie_id": 27205,
    "link": "https://www.themoviedb.org/movie/27205-inception/watch?locale=US",
    "flatrate": ["Max", "Criterion Channel"],
    "rent": ["Apple TV", "Amazon Video"],
    "buy": ["Apple TV", "Amazon Video"]
  }
  ```

### 5.6 `discover_movies`
- **Purpose:** Discover movies using custom filter criteria such as genre, release year range, maximum runtime, and minimum user rating.
- **TMDB API Endpoint:** `GET https://api.themoviedb.org/3/discover/movie`
- **Genre Mapping:** Internal lookup table for TMDB genre IDs (e.g., Action: 28, Comedy: 35, Drama: 18, Sci-Fi: 878, Horror: 27, Animation: 16).
- **Arguments:**
  - `genre` (`str | None`, optional): Name of genre (e.g. `"Sci-Fi"`, `"Action"`, `"Comedy"`).
  - `year_min` (`int | None`, optional): Earliest release year (`primary_release_date.gte`).
  - `year_max` (`int | None`, optional): Latest release year (`primary_release_date.lte`).
  - `max_runtime` (`int | None`, optional): Maximum runtime in minutes (`with_runtime.lte`).
  - `min_rating` (`float | None`, optional): Minimum vote average (`vote_average.gte`, with `vote_count.gte=100` to avoid skewed scores).
- **Output (top 5 results sorted by popularity/rating):**
  ```json
  {
    "filters": {
      "genre": "Sci-Fi",
      "year_min": 1990,
      "year_max": 1999,
      "max_runtime": 120,
      "min_rating": 8.0
    },
    "movies": [
      {
        "id": 603,
        "title": "The Matrix",
        "release_date": "1999-03-30",
        "runtime": 136,
        "vote_average": 8.2,
        "overview": "Set in the 22nd century..."
      }
    ]
  }
  ```

---

## 6. Agent Architecture & Rules (`agent.py`)

- **SDK:** `google-genai` (`from google import genai`).
- **Loop Strategy:** Explicit manual while-loop with `MAX_STEPS = 6`. Automatic function calling is disabled.
- **Trace Generation:** Each tool invocation records `{"tool": name, "args": args, "result_preview": preview_str}` and returns it with the final response.
- **System Instructions:**
  - Always rely on tools for real-time factual data (credits, ratings, release dates, providers) rather than internal memory.
  - When tools return no matches or an error, transparently inform the user without hallucinating results.
  - Format recommendations nicely with titles, release years, brief synopsis, and ratings where available.

---

## 7. Example User Questions and Tool Call Traces

### Example 1: Direct Search & Detail Lookup
- **User:** *"Tell me about the movie Inception, who directed it, and how long it is."*
- **Step 1:** `search_movies(query="Inception", year=None)`
  - *Returns:* Inception ID (`27205`).
- **Step 2:** `get_movie_details(movie_id=27205)`
  - *Returns:* Director Christopher Nolan, runtime 148 min, genres, tagline.
- **Final Answer:** Provides synopsis, confirms Christopher Nolan directed it, and notes the runtime is 2 hours 28 minutes.

### Example 2: Similar Movie Recommendations
- **User:** *"I loved Interstellar. What other movies should I watch next?"*
- **Step 1:** `search_movies(query="Interstellar")`
  - *Returns:* Interstellar ID (`157336`).
- **Step 2:** `get_recommendations(movie_id=157336)`
  - *Returns:* Top recommendations (e.g., *Arrival*, *The Martian*, *Contact*, *Gravity*).
- **Final Answer:** Recommends 4–5 related sci-fi titles with brief explanations of why they match *Interstellar*.

### Example 3: US Streaming Provider Search
- **User:** *"Where can I stream Everything Everywhere All at Once in the US right now?"*
- **Step 1:** `search_movies(query="Everything Everywhere All at Once")`
  - *Returns:* Movie ID (`545611`).
- **Step 2:** `get_watch_providers(movie_id=545611)`
  - *Returns:* US stream subscription platforms (e.g., Netflix / Paramount+ / Showtime) and rental options.
- **Final Answer:** Outlines the available US subscription platforms and digital rental options.

### Example 4: Trending Releases
- **User:** *"What are the top trending movies this week?"*
- **Step 1:** `get_trending(time_window="week")`
  - *Returns:* Top 5 trending movies this week with ratings and overviews.
- **Final Answer:** Presents a list of the 5 trending films with their release dates, ratings, and a brief logline.

### Example 5: Multi-Criteria Discovery
- **User:** *"Can you find a critically acclaimed sci-fi movie from the 1990s that is under 2 hours long?"*
- **Step 1:** `discover_movies(genre="Science Fiction", year_min=1990, year_max=1999, max_runtime=120, min_rating=8.0)`
  - *Returns:* Matching films (e.g., *Terminator 2* (trimmed) or *Ghost in the Shell*, *The Fifth Element*).
- **Final Answer:** Summarizes top candidates fitting the exact year, runtime, and rating thresholds.

### Example 6: Multi-Step Chained Query (Trending + Where to Watch)
- **User:** *"What is the #1 trending movie right now and where can I stream it in the US?"*
- **Step 1:** `get_trending(time_window="day")`
  - *Returns:* Top trending movie (e.g., movie ID `533535`).
- **Step 2:** `get_watch_providers(movie_id=533535)`
  - *Returns:* US streaming and rental platforms.
- **Final Answer:** Identifies the top trending movie and lists its current streaming availability in the US.

---

## 8. Testing Strategy

1. **Unit Tests for Tools (`tests/test_tools.py`):**
   - Mock all outbound `requests.get` calls using `unittest.mock`.
   - Verify proper query parameters, error responses (e.g. 404, 500, network timeout), and response trimming to 5 items.
2. **Agent Loop Tests (`tests/test_agent.py`):**
   - Mock the Gemini client.
   - Verify that model function call triggers execute the corresponding tool in `TOOLS` dictionary.
   - Verify that the trace is recorded and `MAX_STEPS` cap stops runaway execution.
3. **App Integration Tests (`tests/test_app.py`):**
   - Verify `GET /health` returns `{"status": "ok"}` with 200 without calling any API.
   - Verify missing API keys return HTTP 500 naming the missing key.
   - Verify `POST /api/chat` with valid mock returns HTTP 200 with `answer` and `trace`.
