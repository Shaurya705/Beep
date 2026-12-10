# job-feed-starter

A small Python job feed that cleans, deduplicates, filters, and serves fictional job listings from `data/jobs.json` (325 posts). See `ISSUE.md` and `NOTES.md` for background.

## Installation

Requires Python 3.10+. Runtime code uses only the Python standard library; `pytest` is only needed to run tests.

```bash
python -m pip install pytest
```

## Running Tests

```bash
python -m pytest -q
```

## Running the HTTP API

Start the built-in HTTP server (defaults to `0.0.0.0:8000`, or `$PORT` when set):

```bash
python -m jobfeed.api
```

You can also specify `--host` and `--port`:

```bash
python -m jobfeed.api --host 127.0.0.1 --port 8000
```

Host, port, and data path can also be configured via environment variables `JOBFEED_HOST`, `PORT` (or `JOBFEED_PORT`), and `JOBFEED_DATA_PATH`.

### Example Requests

```bash
curl "http://127.0.0.1:8000/health"
curl "http://127.0.0.1:8000/jobs?city=Pune&q=analyst"
```

Supported endpoints and query parameters:
- `GET /` and `GET /health`: service health status (`{"status": "ok", "endpoint": "/jobs"}`)
- `GET /jobs`:
  - `city` (optional): case-insensitive city filter with alias normalization (e.g. `bangalore` -> `Bengaluru`)
  - `q` (optional): case-insensitive substring match against job `title`
  - `fresher_only` (optional, default `true`): set `false` to include all experience levels

## Deploying to Render

This repository uses only Python's standard library at runtime (no `requirements.txt` needed) and includes `render.yaml`.

To deploy manually as a Render Web Service:
- **Runtime:** Python 3
- **Build Command:** `python -m compileall -q jobfeed`
- **Start Command:** `python -m jobfeed.api`
- **Health Check Path:** `/health`

