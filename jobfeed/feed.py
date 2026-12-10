"""Tiny job feed for freshers. Read data/jobs.json, clean it, and filter it."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "gurgaon": "Gurugram",
    "delhi": "New Delhi",
    "navi mumbai": "Mumbai",
}

_TRACKING_PARAM_NAMES = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "ref",
    "trk",
}


def load(path="data/jobs.json"):
    target = Path(path)
    if path == "data/jobs.json" and not target.exists():
        target = Path(__file__).resolve().parent.parent / "data" / "jobs.json"
    with open(target, encoding="utf-8") as f:
        return json.load(f)


def normalize_city(city):
    if not city:
        return ""
    cleaned = " ".join(str(city).split())
    if not cleaned:
        return ""
    return CITY_ALIASES.get(cleaned.lower(), cleaned.title())


def min_years(experience):
    """Smallest number of years a post accepts. 'Fresher'/'Internship' = 0."""
    if experience is None:
        return None
    if isinstance(experience, (int, float)) and not isinstance(experience, bool):
        return int(experience)
    e = str(experience).strip().lower()
    if not e:
        return None
    if "fresher" in e or "intern" in e:
        return 0
    nums = re.findall(r"\d+", e)
    return min(int(n) for n in nums) if nums else None


def is_fresher(job):
    """A post is for freshers if it accepts 0 or 1 years."""
    y = min_years(job.get("experience"))
    return y is not None and y <= 1


def _canonical_url(url):
    """Normalize a URL and strip tracking parameters for duplicate comparison."""
    if not url:
        return ""
    raw = str(url).strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAM_NAMES
    ]
    filtered_query.sort()
    path = parts.path.rstrip("/") or "/" if parts.path else ""
    return urlunsplit((
        parts.scheme.lower(),
        parts.netloc.lower(),
        path,
        urlencode(filtered_query, doseq=True),
        "",
    ))


def _norm_text(value):
    if not value:
        return ""
    return " ".join(str(value).split()).lower()


def dedupe(jobs):
    """Remove the same post listed twice (same company + title + city or canonical URL)."""
    seen_keys = set()
    seen_urls = set()
    out = []
    for j in jobs:
        company = _norm_text(j.get("company"))
        title = _norm_text(j.get("title"))
        city = _norm_text(j.get("city"))
        key = (company, title, city)
        url = _canonical_url(j.get("url"))

        has_identity = any(key)
        is_dup = (has_identity and key in seen_keys) or (bool(url) and url in seen_urls)
        if not is_dup:
            if has_identity:
                seen_keys.add(key)
            if url:
                seen_urls.add(url)
            out.append(j)
    return out


def _date_sort_key(job):
    """Return a sort key placing valid newest dates first and missing/invalid dates last."""
    raw = job.get("posted_on")
    if not raw:
        return (0, datetime.min)
    text = str(raw).strip()
    if not text:
        return (0, datetime.min)
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        dt = None
        for fmt in ("%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            return (0, datetime.min)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return (1, dt)


def fresher_feed(jobs):
    return [dict(j, city=normalize_city(j.get("city", ""))) for j in dedupe(jobs) if is_fresher(j)]


def search(jobs, city=None, role_contains=None, fresher_only=True):
    """Filter, normalize, dedupe, and sort jobs newest first."""
    city_filter = normalize_city(city) if city is not None else ""
    role_filter = " ".join(str(role_contains).split()).lower() if role_contains is not None else ""

    results = []
    for job in dedupe(jobs):
        if fresher_only and not is_fresher(job):
            continue

        normalized_job_city = normalize_city(job.get("city", ""))
        if city_filter and normalized_job_city.lower() != city_filter.lower():
            continue

        if role_filter:
            title_text = " ".join(str(job.get("title") or "").split()).lower()
            if role_filter not in title_text:
                continue

        results.append(dict(job, city=normalized_job_city))

    results.sort(key=_date_sort_key, reverse=True)
    return results
