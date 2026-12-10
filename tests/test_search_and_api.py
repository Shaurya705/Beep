import copy
import io
import json
from pathlib import Path
from types import SimpleNamespace

from jobfeed.api import DEFAULT_DATA_PATH, DEFAULT_HOST, JobFeedHandler, create_server
from jobfeed.feed import dedupe, fresher_feed, load, min_years, normalize_city, search


def test_normalize_city_aliases_and_whitespace():
    assert normalize_city("bangalore") == "Bengaluru"
    assert normalize_city("BANGALORE") == "Bengaluru"
    assert normalize_city("  Gurgaon  ") == "Gurugram"
    assert normalize_city("  NAVI   MUMBAI ") == "Mumbai"
    assert normalize_city("deLHi") == "New Delhi"
    assert normalize_city("  san   francisco ") == "San Francisco"
    assert normalize_city("") == ""
    assert normalize_city(None) == ""


def test_min_years_formats_and_missing():
    assert min_years("0-2 yrs") == 0
    assert min_years("1-3 years") == 1
    assert min_years("0 to 1 year") == 0
    assert min_years("3-5 years") == 3
    assert min_years("5+ years") == 5
    assert min_years("Fresher") == 0
    assert min_years("Freshers welcome") == 0
    assert min_years("Internship") == 0
    assert min_years("At least 2 years") == 2
    assert min_years("") is None
    assert min_years(None) is None
    assert min_years("Not specified") is None


def test_dedupe_case_tracking_params_and_missing_fields():
    first = {
        "id": "1",
        "company": "Acme Labs",
        "title": "Data Analyst",
        "city": "Pune",
        "url": "https://x.example/1",
    }
    dup_utm = {
        "id": "2",
        "company": "ACME  LABS",
        "title": "data analyst",
        "city": "pune",
        "url": "https://x.example/1?utm_source=feed&utm_campaign=nov",
    }
    dup_url_only = {
        "id": "3",
        "company": "Acme Labs",
        "title": "Data Analyst Intern",
        "city": "Pune",
        "url": "https://x.example/1?utm_campaign=repost",
    }
    distinct_query = {
        "id": "4",
        "company": "Beta Corp",
        "title": "Data Analyst",
        "city": "Pune",
        "url": "https://x.example/1?job_id=99&utm_source=feed",
    }
    missing_fields_a = {"title": "QA Engineer"}
    missing_fields_b = {"title": "qa engineer"}

    result = dedupe([first, dup_utm, dup_url_only, distinct_query, missing_fields_a, missing_fields_b])
    assert [item["title"] for item in result] == ["Data Analyst", "Data Analyst", "QA Engineer"]
    assert result[0]["id"] == "1"
    assert result[1]["id"] == "4"


def test_search_filters_fresher_sorting_and_immutability():
    jobs = [
        {
            "id": "1",
            "title": "Senior Data Analyst",
            "company": "Acme",
            "city": "bangalore",
            "experience": "3-5 years",
            "posted_on": "2026-11-28",
            "url": "https://x/1",
        },
        {
            "id": "2",
            "title": "Data Analyst",
            "company": "Beta",
            "city": "PUNE",
            "experience": "0-2 yrs",
            "posted_on": "2026-11-20",
            "url": "https://x/2",
        },
        {
            "id": "3",
            "title": "Junior Data Analyst",
            "company": "Gamma",
            "city": "Pune",
            "experience": "1-3 years",
            "posted_on": "2026-11-25",
            "url": "https://x/3",
        },
        {
            "id": "4",
            "title": "Business Analyst",
            "company": "Delta",
            "city": "bangalore",
            "experience": "Fresher",
            "posted_on": "",
            "url": "https://x/4",
        },
        {
            "id": "5",
            "title": "Backend Engineer",
            "company": "Epsilon",
            "city": "Gurugram",
            "experience": "0-1 years",
            "url": "https://x/5",
        },
    ]
    snapshot = copy.deepcopy(jobs)

    # Combined city + role filter, fresher_only=True, newest first
    pune_analysts = search(jobs, city="pune", role_contains="analyst", fresher_only=True)
    assert [j["id"] for j in pune_analysts] == ["3", "2"]
    assert all(j["city"] == "Pune" for j in pune_analysts)

    # Alias city matching
    blr_jobs = search(jobs, city="BANGALORE", fresher_only=False)
    assert [j["id"] for j in blr_jobs] == ["1", "4"]
    assert all(j["city"] == "Bengaluru" for j in blr_jobs)

    # fresher_only=False includes 3-5 years; missing dates go last
    all_analysts = search(jobs, role_contains="analyst", fresher_only=False)
    assert [j["id"] for j in all_analysts] == ["1", "3", "2", "4"]

    # Empty / None parameters return all matching fresher jobs sorted newest first, missing dates last
    all_freshers_empty = search(jobs, city="", role_contains="   ", fresher_only=True)
    all_freshers_none = search(jobs, city=None, role_contains=None, fresher_only=True)
    assert [j["id"] for j in all_freshers_empty] == ["3", "2", "4", "5"]
    assert all_freshers_empty == all_freshers_none

    # Original input must not be mutated
    assert jobs == snapshot

    # Missing experience is excluded when fresher_only=True and included when fresher_only=False
    no_exp_jobs = [{"id": "9", "title": "Analyst", "city": "Pune", "posted_on": "2026-11-29"}]
    assert search(no_exp_jobs, fresher_only=True) == []
    assert [j["id"] for j in search(no_exp_jobs, fresher_only=False)] == ["9"]


def test_fresher_feed_on_dataset():
    jobs = load("data/jobs.json")
    feed = fresher_feed(jobs)
    assert len(feed) > 0
    assert all(j["city"] not in ("bangalore", "delhi", "gurgaon", "navi mumbai", "PUNE") for j in feed)


class _MemorySocket:
    """In-memory socket-like object for driving BaseHTTPRequestHandler without network I/O."""

    def __init__(self, raw_request: bytes):
        self._rfile = io.BytesIO(raw_request)
        self._wfile = io.BytesIO()

    def makefile(self, mode, *args, **kwargs):
        if "r" in mode:
            return self._rfile
        return self._wfile

    def sendall(self, data: bytes):
        self._wfile.write(data)

    def raw_response(self) -> bytes:
        return self._wfile.getvalue()


def _dispatch(path, method="GET", data_path=DEFAULT_DATA_PATH):
    raw_req = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode("ascii")
    sock = _MemorySocket(raw_req)
    server = SimpleNamespace(data_path=Path(data_path), quiet=True)
    JobFeedHandler(sock, ("127.0.0.1", 0), server)
    raw_resp = sock.raw_response()
    header_bytes, _, body_bytes = raw_resp.partition(b"\r\n\r\n")
    status_line = header_bytes.split(b"\r\n", 1)[0].decode("ascii")
    status_code = int(status_line.split()[1])
    return status_code, json.loads(body_bytes.decode("utf-8"))


def test_api_endpoints_and_error_handling(tmp_path):
    # GET /jobs with no query parameters
    status, all_freshers = _dispatch("/jobs")
    assert status == 200
    assert isinstance(all_freshers, list)
    assert len(all_freshers) > 0
    all_dates = [j["posted_on"] for j in all_freshers]
    assert all_dates == sorted(all_dates, reverse=True)

    status, body = _dispatch("/jobs?city=Pune&q=analyst")
    assert status == 200
    assert isinstance(body, list)
    assert len(body) == 1
    assert body[0]["city"] == "Pune"
    assert "analyst" in body[0]["title"].lower()

    # fresher_only=false returns all matching experience levels sorted newest first
    status, all_pune_analysts = _dispatch("/jobs?city=Pune&q=analyst&fresher_only=false")
    assert status == 200
    assert len(all_pune_analysts) == 3
    dates = [j["posted_on"] for j in all_pune_analysts]
    assert dates == sorted(dates, reverse=True)

    # Alias city and empty/malformed query params
    status, blr_body = _dispatch("/jobs?city=bangalore&q=")
    assert status == 200
    assert len(blr_body) > 0
    assert all(j["city"] == "Bengaluru" for j in blr_body)

    status, malformed_body = _dispatch("/jobs?city=Pune&&q&%ZZ")
    assert status == 200
    assert isinstance(malformed_body, list)
    assert all(j["city"] == "Pune" for j in malformed_body)

    # Invalid fresher_only
    status, err = _dispatch("/jobs?fresher_only=maybe")
    assert status == 400
    assert "error" in err

    # Unknown path
    status, err = _dispatch("/unknown")
    assert status == 404
    assert "error" in err

    # Unsupported HTTP method
    status, err = _dispatch("/jobs", method="POST")
    assert status == 405
    assert "error" in err

    # Missing data file handled gracefully without exposing internal path
    missing_path = tmp_path / "does_not_exist.json"
    status, err = _dispatch("/jobs", data_path=missing_path)
    assert status == 500
    assert err == {"error": "Job data is unavailable"}
    assert str(missing_path) not in json.dumps(err)

    # Corrupt JSON data file handled gracefully without exposing details
    corrupt_path = tmp_path / "corrupt.json"
    corrupt_path.write_text("{not valid json", encoding="utf-8")
    status, err = _dispatch("/jobs", data_path=corrupt_path)
    assert status == 500
    assert err == {"error": "Job data is unavailable"}

    # Health & root endpoints
    for route in ("/", "/health"):
        status, health = _dispatch(route)
        assert status == 200
        assert health == {"status": "ok", "endpoint": "/jobs"}


def test_render_host_port_and_cwd_independent_load(monkeypatch, tmp_path):
    assert DEFAULT_HOST == "0.0.0.0"

    # load() default path resolves even from an unrelated working directory
    monkeypatch.chdir(tmp_path)
    jobs = load()
    assert len(jobs) == 325

    # create_server respects Render's PORT env var and binds to 0.0.0.0 by default
    monkeypatch.setenv("PORT", "0")
    monkeypatch.delenv("JOBFEED_HOST", raising=False)
    monkeypatch.delenv("JOBFEED_PORT", raising=False)
    server = create_server(quiet=True)
    try:
        assert server.server_address[0] == "0.0.0.0"
        assert server.server_address[1] > 0
        assert server.data_path.is_file()
    finally:
        server.server_close()
