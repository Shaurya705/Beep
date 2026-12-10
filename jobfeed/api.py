"""Minimal HTTP API for the job feed using Python's built-in HTTP server."""
import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from jobfeed.feed import load, search

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8000
DEFAULT_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "jobs.json"


class JobFeedHandler(BaseHTTPRequestHandler):
    """HTTP request handler exposing GET /jobs and health endpoints."""

    def log_message(self, format, *args):
        if not getattr(self.server, "quiet", False):
            super().log_message(format, *args)

    def _send_json(self, status_code, payload, head_only=False):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(int(status_code))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def _method_not_allowed(self):
        self._send_json(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "Method not allowed"})

    def _handle_read(self, head_only=False):
        try:
            parsed = urlsplit(self.path)
            path = parsed.path.rstrip("/") or "/"
            if path in ("/", "/health"):
                self._send_json(
                    HTTPStatus.OK,
                    {"status": "ok", "endpoint": "/jobs"},
                    head_only=head_only,
                )
                return
            if path != "/jobs":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"}, head_only=head_only)
                return

            params = parse_qs(parsed.query, keep_blank_values=True)
            city = params.get("city", [None])[0]
            role_query = params.get("q", [None])[0]

            fresher_only = True
            if "fresher_only" in params:
                raw_fresher = params["fresher_only"][0].strip().lower()
                if raw_fresher in ("", "true", "1", "yes"):
                    fresher_only = True
                elif raw_fresher in ("false", "0", "no"):
                    fresher_only = False
                else:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Invalid fresher_only parameter"},
                        head_only=head_only,
                    )
                    return

            try:
                jobs = load(self.server.data_path)
                if not isinstance(jobs, list):
                    raise ValueError("Job dataset must be a JSON array")
            except (FileNotFoundError, OSError, json.JSONDecodeError, ValueError):
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": "Job data is unavailable"},
                    head_only=head_only,
                )
                return

            results = search(
                jobs,
                city=city,
                role_contains=role_query,
                fresher_only=fresher_only,
            )
            self._send_json(HTTPStatus.OK, results, head_only=head_only)
        except Exception:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "Internal server error"},
                head_only=head_only,
            )

    def do_GET(self):
        self._handle_read(head_only=False)

    def do_HEAD(self):
        self._handle_read(head_only=True)

    def do_POST(self):
        self._method_not_allowed()

    def do_PUT(self):
        self._method_not_allowed()

    def do_PATCH(self):
        self._method_not_allowed()

    def do_DELETE(self):
        self._method_not_allowed()


class JobFeedServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying dataset path configuration."""

    def __init__(self, server_address, RequestHandlerClass, data_path=DEFAULT_DATA_PATH, quiet=False):
        self.data_path = Path(data_path)
        self.quiet = quiet
        super().__init__(server_address, RequestHandlerClass)


def create_server(host=None, port=None, data_path=None, quiet=False):
    """Create and configure the JobFeedServer instance."""
    resolved_host = host if host is not None else (os.environ.get("JOBFEED_HOST") or DEFAULT_HOST)
    resolved_port = (
        int(port)
        if port is not None
        else int(os.environ.get("PORT") or os.environ.get("JOBFEED_PORT") or DEFAULT_PORT)
    )
    resolved_data = (
        Path(data_path)
        if data_path is not None
        else Path(os.environ.get("JOBFEED_DATA_PATH") or DEFAULT_DATA_PATH)
    )
    return JobFeedServer((resolved_host, resolved_port), JobFeedHandler, data_path=resolved_data, quiet=quiet)


def run_server(host=None, port=None, data_path=None):
    """Start the HTTP server and serve until interrupted."""
    server = create_server(host=host, port=port, data_path=data_path)
    bound_host, bound_port = server.server_address
    print(f"Job feed API listening on http://{bound_host}:{bound_port}/jobs", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the job-feed HTTP API.")
    parser.add_argument("--host", default=None, help=f"Host to bind (default: {DEFAULT_HOST})")
    parser.add_argument("--port", type=int, default=None, help=f"Port to bind (default: {DEFAULT_PORT})")
    parser.add_argument("--data", default=None, help="Path to jobs JSON data file")
    args = parser.parse_args(argv)
    run_server(host=args.host, port=args.port, data_path=args.data)


if __name__ == "__main__":
    main()
