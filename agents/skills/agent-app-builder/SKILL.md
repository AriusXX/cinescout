---
name: agent-app-builder
description: Conventions for specifying, implementing and testing the course final project, a Flask web app in final/ where a Gemini agent answers user questions by calling custom Python tools. Use when writing SPEC.md, writing or changing app code, adding a tool, writing the Dockerfile, or running tests for the final project.
---

# Agent app builder

The final project is a small web app, deployed as a container on Cloud Run, where an LLM agent
answers the user's question by deciding which custom tools to call. The person who owns this repo
has to explain every file on camera, so **clarity beats cleverness**: small files, plain Python,
a comment at the top of every function saying what it does and why.

## Work in this order

1. **Spec first.** Write `final/SPEC.md` before any code: the app's purpose, each tool (name,
   inputs, outputs, which external API it calls), the HTTP routes, and 4–6 example user questions
   with the tool calls you expect each one to trigger. Show it to the user and wait for approval.
2. **Implement** using the layout below. Commit after each working piece with a clear message
   (`git add final && git commit -m "..."`), so the git log tells the story.
3. **Test** (see Testing). Fix failures before moving on.
4. **Deploy** only via the `cloud-run-secure-deploy` skill.

## Layout (all inside `final/`)

```
app.py            Flask routes only: GET /, POST /api/chat, GET /health
agent.py          The agent loop: send messages + tool declarations to Gemini, run tool calls, repeat
tools.py          One plain function per tool + a TOOLS dict mapping name -> function
templates/index.html
static/app.js     Chat UI; also renders the tool-call trace for each answer
static/style.css
tests/            pytest tests; external HTTP is mocked
requirements.txt  flask, gunicorn, google-genai, requests, pytest (pin major versions)
Dockerfile
.dockerignore     excludes .env, .git, tests, __pycache__, .agents
.gitignore        includes .env and __pycache__/
.env.example      variable names only, no values
SPEC.md
```

## Agent rules

- Use the `google-genai` SDK (`from google import genai`). Read the key with
  `os.environ["GEMINI_API_KEY"]` and the model with `os.environ.get("GEMINI_MODEL", <current flash model>)`.
  Check the SDK docs for the current Flash model name rather than guessing.
- Write the tool loop **by hand** (do not use automatic function calling): call the model, and while
  the response contains function calls, run each one through `TOOLS[name](**args)`, append the result
  as a function response, and call the model again. Stop after `MAX_STEPS = 6`.
- Record every tool call as `{"tool": name, "args": args, "result_preview": short_string}` and return
  this `trace` with the final answer so the UI can show which tools the agent used.
- System instruction: the agent should use tools for any factual data instead of answering from memory,
  and say so plainly when a tool returns nothing.
- Keep chat history on the client and send it with each request; the server stays stateless (Cloud Run
  can run several instances and restart them at any time).

## Tool rules

- Each tool is a plain function with type hints and a docstring; the docstring is what the model reads,
  so describe when to use it and what each argument means.
- Every outbound HTTP call uses `timeout=10` and returns a small dict (trim lists to ~5 items and only
  the fields the answer needs). On an error, return `{"error": "..."}` rather than raising.
- API keys come only from `os.environ`. Never hard-code, log or return a key.

## Web app rules

- `app.py` reads `PORT` via gunicorn, not `app.run` in production.
- `/health` returns `{"status": "ok"}` without calling any external API.
- If a required env var is missing, `/api/chat` returns a clear 500 error message naming the variable
  (but never its value).

## Dockerfile pattern

```dockerfile
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 120 app:app
```

No `ENV` or `ARG` lines may hold a key.

## Testing

1. `python -m pytest -q` in `final/`: unit tests for each tool with `requests` mocked, a test that
   `/health` returns 200, and a test of the agent loop with a fake model client that requests one tool call.
2. Local container run:
   ```bash
   docker build -t final-local .
   docker run --rm -p 8080:8080 -e PORT=8080 --env-file .env final-local
   ```
   Then `curl localhost:8080/health` and one `curl -X POST localhost:8080/api/chat ...` request.
   If Docker is not installed, run `flask --app app run --port 8080` with the `.env` loaded instead
   and say so.
