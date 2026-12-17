# CineScout 🎬

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)
![Google Cloud Run](https://img.shields.io/badge/Google%20Cloud-Run-4285F4?logo=googlecloud&logoColor=white)
![Gemini](https://img.shields.io/badge/AI-Gemini%20agent-8E75B2?logo=googlegemini&logoColor=white)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)

> A conversational movie-discovery web app powered by a **Google Gemini agent** that calls **The Movie Database (TMDB)** API through custom Python tools — containerized and deployed on **Google Cloud Run** with every API key held in **Secret Manager**.



Built as the final project for `Internet, Cloud & Security — CS430P` at Portland State University.

---

## What it does

Ask CineScout a question in plain English — like *"What's the #1 trending movie right now and where can I stream it in the US?"* — and the Gemini agent picks the right TMDB tools, chains them when needed, and answers with live data. Every call is shown in the UI as an **execution trace**, so you can see how it got there.


![CineScout UI](images/demo.png)

## Skills demonstrated

- **AI agent engineering** — hand-written tool-calling loop over the Gemini SDK, six TMDB tools, a step cap, and a per-call trace shown in the UI.
- **Cloud deployment** — Dockerized Python service on Google Cloud Run (Cloud Build + Artifact Registry).
- **Security** — API keys live in Secret Manager, injected at runtime; never in source, the image, or git.
- **Testing** — `pytest` across tools, agent loop, and routes, including error paths.
- **Clean architecture** — web layer, agent loop, and tools cleanly separated, driven by a written `SPEC.md`.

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

The server doesn't store conversation history — the browser sends the full chat with each message. That lets Cloud Run run several copies of the app and scale up under load, since any copy can handle any request.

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
