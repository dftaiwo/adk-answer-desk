# Harborline answer desk: a natural-language answer service built with Google ADK

Companion code for the article *One Question, Four APIs, Any Format*.
A Google ADK 2.16 `Workflow` takes a plain-English question, lets Gemini
decide which of four HTTP APIs to call, and routes the facts to a writer
for the format you want: `table`, `brief`, `email` or `json`.

Harborline Freight, its customers, containers and vessels are fictional.
All data is synthetic.

## Quick start

```bash
uv sync
cp .env.example .env          # add GOOGLE_API_KEY
uv run uvicorn harborline_apis.app:app --port 8100     # terminal 1: the APIs

# terminal 2: ask from the command line...
uv run --env-file .env python -m harborline_desk \
  "Which of our Lagos-bound containers are at risk of demurrage this week?" table

# ...or run the HTTP service and open http://127.0.0.1:8080
uv run --env-file .env uvicorn service.app:app --port 8080

# ...or explore the graph and events in ADK's dev UI
uv run --env-file .env adk web .
```

## Run it with Docker

```bash
cp .env.example .env          # add GOOGLE_API_KEY
docker compose up --build     # the APIs and the desk; open http://localhost:8080
```

Or open the repo in GitHub Codespaces: add `GOOGLE_API_KEY` as a Codespaces
secret and the dev container installs everything.

## Tests

```bash
uv run pytest                                  # offline: no key, ~0.2 s
uv run --env-file .env pytest -m live          # real Gemini, ~1 min
```

## Layout

| Path | What |
|---|---|
| `harborline_apis/` | The fictional APIs (FastAPI) and synthetic data |
| `harborline_desk/tools.py` | Function tools wrapping the APIs |
| `harborline_desk/agent.py` | The `Workflow`: researcher, format choice, four writers |
| `harborline_desk/desk.py` | `answer()`: runs the workflow, collects answer and trace |
| `service/` | `POST /ask` and the desk page |
| `tests/` | Offline tests (scripted models) and `live` tests |
| `scripts/` | Timing, thinking-level measurement, screenshots |
| `docs/` | Transcripts and screenshots quoted in the article |

## Versions

Python 3.13, google-adk 2.16.0, google-genai 3.9.0, FastAPI 0.166.0,
model `gemini-3.8-flash` (override with `HARBORLINE_MODEL`).

## Licence

Apache License 2.0 (see `LICENSE`). Copyright 2026 Femi TAIWO.
