# Notes
- Broken: `normalize_city()` was case-sensitive and kept extra whitespace; `min_years()` picked `nums[-1]` (maximum instead of minimum); `dedupe()` compared raw case-sensitive keys and ignored tracking URL parameters.
- Changed: Lowercased/collapsed whitespace in `normalize_city()`, took `min()` of parsed numbers in `min_years()` with `None` guards, and made `dedupe()` case-insensitive while stripping tracking params (`utm_*`, `fbclid`, `gclid`, etc.) from URLs.
- Added: `search(jobs, city=None, role_contains=None, fresher_only=True)` in `jobfeed/feed.py` (non-mutating, newest-first sorting, safe missing-date handling), `jobfeed/api.py` (`GET /jobs`), and `tests/test_search_and_api.py`.
- Not implemented / discarded: Frontend track (mobile-first web page & deployment) was left out to keep scope strictly on the backend track; external web frameworks were avoided in favor of stdlib `http.server`.
- Limitations: `data/jobs.json` is re-read per HTTP request without in-memory caching, and non-`YYYY-MM-DD` date strings rely on ISO/common date formats.
