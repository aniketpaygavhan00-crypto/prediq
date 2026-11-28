"""Where analysis results live between requests.

* Local / Docker: JSON files in the system temp dir, deleted after 2 hours.
* Vercel (or anywhere serverless): set the Upstash Redis REST variables
  (UPSTASH_REDIS_REST_URL/TOKEN or KV_REST_API_URL/TOKEN) and results go to Redis with a 2-hour expiry.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
import urllib.request
from pathlib import Path

TTL = 2 * 3600


def _creds():
    url = os.environ.get("UPSTASH_REDIS_REST_URL") or os.environ.get("KV_REST_API_URL")
    token = os.environ.get("UPSTASH_REDIS_REST_TOKEN") or os.environ.get("KV_REST_API_TOKEN")
    return (url, token) if url and token else (None, None)


def using_redis() -> bool:
    return _creds()[0] is not None


def _redis(*command):
    url, token = _creds()
    req = urllib.request.Request(url, data=json.dumps(command).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        body = json.load(resp)
    if "error" in body:
        raise RuntimeError(body["error"])
    return body.get("result")


def _dir() -> Path:
    d = Path(os.environ.get("RESULT_DIR", Path(tempfile.gettempdir()) / "student_analyzer"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def save(rid: str, data: dict) -> None:
    text = json.dumps(data)
    if using_redis():
        _redis("SET", f"sa:{rid}", text, "EX", TTL)
        return
    d = _dir()
    for old in d.glob("*.json"):  # expire old uploads
        if old.stat().st_mtime < time.time() - TTL:
            old.unlink(missing_ok=True)
    (d / f"{rid}.json").write_text(text, encoding="utf-8")


def load(rid: str) -> dict | None:
    if using_redis():
        text = _redis("GET", f"sa:{rid}")
    else:
        f = _dir() / f"{rid}.json"
        text = f.read_text(encoding="utf-8") if f.exists() else None
    return json.loads(text) if text else None
