# CineScout 🎬

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)
![Google Cloud Run](https://img.shields.io/badge/Google%20Cloud-Run-4285F4?logo=googlecloud&logoColor=white)
![Gemini](https://img.shields.io/badge/AI-Gemini%20agent-8E75B2?logo=googlegemini&logoColor=white)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)

> A conversational movie-discovery web app powered by a **Google Gemini agent** that calls **The Movie Database (TMDB)** API through custom Python tools — containerized and deployed on **Google Cloud Run** with every API key held in **Secret Manager**.

**Live demo:** https://final-ptwskeix4q-uw.a.run.app · **Screencast:** https://media.pdx.edu/media/t/1_rpqclmkm

Built as the final project for `<Internet, Cloud & Security — CS course>` at Portland State University.

---

## What it does

Ask CineScout a question in plain English — *"Find a critically acclaimed 90s sci-fi film under two hours"* or *"Where can I stream Interstellar in the US?"* — and the Gemini agent decides which TMDB tools to call, chains them when needed, and answers with real, up-to-date data. Every tool call the agent makes is surfaced to the UI as an **execution trace**, so you can see exactly how it reached its answer.


![CineScout UI](images/demo.png)

## Skills demonstrated

- **AI agent engineering** — a hand-written tool-calling loop (automatic function calling disabled) over the `google-genai` SDK, with six TMDB tools, a `MAX_STEPS` cap to prevent runaway execution, and a transparent per-call trace returned to the client.
- **Cloud deployment** — Dockerized Python service deployed to Google Cloud Run, with images built remotely via Cloud Build and stored in Artifact Registry.
- **Security / secret management** — API keys never appear in source, the image, git history, or logs. They live in Google Cloud Secret Manager and are injected at runtime as environment variables. `.env` is git-ignored; a pre-deploy check refuses to ship if a key is found in a tracked file.
- **Testing** — `pytest` suite covering each tool (mocked HTTP), the agent loop (mocked Gemini client), and the HTTP routes, including error paths.
- **Clean architecture** — clear separation between the web layer (`app.py`), the agent loop (`agent.py`), and the tool definitions (`tools.py`), driven by a written spec (`SPEC.md`).

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>chat UI] -->|POST /api/chat<br/>message + history| F[Flask app.py]
    F --> A[Agent loop<br/>agent.py]
    A <-->|function calls| G[Gemini<br/>google-genai]
    A -->|execute tool| T[TMDB tools<br/>tools.py]
    T -->|HTTPS, 10s timeout| TMDB[(TMDB API v3)]
    A -->|answer + trace| F --> U
    subgraph Cloud Run container
        F
        A
        T
    end
    S[Secret Manager] -. injected at runtime .-> F
```

The server is **stateless** — conversation history is kept on the client and sent with each request — which keeps the Cloud Run container horizontally scalable.

## Tech stack

Python 3.12 · Flask · Gunicorn · `google-genai` (Gemini) · TMDB API v3 · Docker · Google Cloud Run / Cloud Build / Artifact Registry / Secret Manager · pytest

## Run it locally

```bash
# 1. Clone and enter the project
git clone https://github.com/AriusXX/cinescout.git
cd cinescout

# 2. Create a virtual environment and install dependencies
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. Provide your API keys
cp .env.example .env             # then edit .env and add your GEMINI_API_KEY and TMDB_API_KEY
export $(grep -v '^#' .env | xargs)   # load them into the shell

# 4. Run
python app.py                    # serves on http://localhost:8080
```

Run the test suite:

```bash
python -m pytest -q
```

## Deploy to Cloud Run (secret-managed)

Keys are read once from the git-ignored `.env`, stored as Secret Manager secrets, and bound to the service at deploy time — they never touch the image or the command line:

```bash
bash .agents/skills/cloud-run-secure-deploy/scripts/deploy.sh
```

After deploying, you can confirm the keys are stored as secret references rather than plaintext:

```bash
gcloud run services describe final --region us-west1 \
  --format='yaml(spec.template.spec.containers[0].env)'
# each key shows as a secretKeyRef, not a value
```

## Security notes

- **No secrets in the repo.** `.env` is git-ignored and keys are served from Secret Manager; the only token in the codebase is a dummy value used by the tests.
- **Fail-closed on missing config.** `/api/chat` returns a clear HTTP 500 naming the missing variable, without leaking its value.
- **Defensive external calls.** Every TMDB request uses a 10-second timeout, results are trimmed to five items, and failures return a clean error instead of raising.

## Project structure

```
.
├── SPEC.md               # Full specification (routes, tools, agent rules, tests)
├── app.py                # Flask routes: GET /, POST /api/chat, GET /health
├── agent.py              # Gemini agent loop + manual tool calling
├── tools.py              # Six TMDB tools and the TOOLS registry
├── templates/index.html  # Single-page chat interface
├── static/               # Frontend JS (chat + trace rendering) and CSS
├── tests/                # pytest: tools, agent loop, routes
├── Dockerfile            # Python 3.12-slim + gunicorn
└── .agents/skills/       # Agent skills, incl. the secure Cloud Run deploy
```

See **[SPEC.md](SPEC.md)** for the complete specification: every route, tool signature, agent rule, and test.
