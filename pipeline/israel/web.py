"""Small GET/POST-JSON helper that respects rate limits. Stdlib only."""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "codex-civica/0.2 (law import; low volume)"
MAX_WAIT = 120


def get_json(url: str, params: dict | None = None, *, post: bool = False, body: dict | None = None, attempts: int = 8) -> dict:
    query = urllib.parse.urlencode(params or {}, quote_via=urllib.parse.quote)
    data = json.dumps(body).encode() if body else query.encode() if post else None
    headers = {"User-Agent": USER_AGENT} | ({"Content-Type": "application/json"} if body else {})
    full = url if post or not query else f"{url}?{query}"
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(full, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8-sig"))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == attempts:
                raise
            retry_after = e.headers.get("Retry-After", "")
            wait = int(retry_after) + 1 if retry_after.isdigit() else 5 * 2 ** attempt
        except (urllib.error.URLError, TimeoutError):
            if attempt == attempts:
                raise
            wait = 5 * attempt
        if wait > MAX_WAIT:
            raise RuntimeError(f"server asked to wait {wait}s; try again later")
        logging.info("waiting %ds before retrying %s", wait, urllib.parse.urlsplit(url).netloc)
        time.sleep(wait)
    raise AssertionError("unreachable")
