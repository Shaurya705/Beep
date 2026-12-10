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

Start the built-in HTTP server (defaults to `127.0.0.1:8000`):

```bash
python -m jobfeed.api --host 127.0.0.1 --port 8000
```

Host, port, and data path can also be configured via environment variables `JOBFEED_HOST`, `JOBFEED_PORT`, and `JOBFEED_DATA_PATH`.

### Example Request

```bash
curl "http://127.0.0.1:8000/jobs?city=Pune&q=analyst"
```

Supported query parameters on `GET /jobs`:
- `city` (optional): case-insensitive city filter with alias normalization (e.g. `bangalore` -> `Bengaluru`)
- `q` (optional): case-insensitive substring match against job `title`
- `fresher_only` (optional, default `true`): set `false` to include all experience levels

