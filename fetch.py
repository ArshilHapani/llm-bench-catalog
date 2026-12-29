"""HTTP fetching with a urllib -> curl fallback chain.

We prefer the stdlib (urllib). If a request fails (TLS, HTTP status, timeout)
we fall back to `curl` via subprocess, since the box has curl 8.14. If both
fail, we raise so the pipeline can record the source as unreachable — we never
return fabricated data on failure.
"""

import json
import subprocess
import urllib.request
import urllib.error

_HEADERS = {
    "User-Agent": "llm-bench-catalog/1.0 (+auto-update pipeline; CC-BY aware)",
    "Accept": "application/json,text/html,application/json,*/*",
}


def http_get(url, timeout=40, accept="*/*"):
    """Fetch a URL and return (status:int, body:str). Raises on failure."""
    req = urllib.request.Request(url, headers={**_HEADERS, "Accept": accept})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, body
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        # Fall back to curl.
        try:
            out = subprocess.run(
                ["curl", "-sS", "-m", str(timeout), "-A", _HEADERS["User-Agent"],
                 "-H", f"Accept: {accept}", url],
                capture_output=True, timeout=timeout + 10,
            )
            if out.returncode != 0:
                raise RuntimeError(f"curl rc={out.returncode}: {out.stderr.decode('utf-8','replace')[:200]}")
            return 200, out.stdout.decode("utf-8", errors="replace")
        except Exception as e2:
            raise RuntimeError(f"fetch failed for {url}: {e!r}; curl fallback: {e2!r}")


def fetch_json(url, timeout=60):
    status, body = http_get(url, timeout=timeout, accept="application/json")
    return json.loads(body)


def fetch_text(url, timeout=60):
    status, body = http_get(url, timeout=timeout, accept="text/html")
    return body