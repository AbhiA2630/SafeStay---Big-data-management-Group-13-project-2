"""Cached, throttled HTTP. EVERY API call in the project goes through here. Owner: C.

Rules from the assignment:
  - save every response to disk with the time it was received
  - reuse saved responses instead of calling again
  - wait >= 1 s between calls to the same service

Usage:
    from common.cache import cached_get, cached_post
    data, meta = cached_get("xotelo", url, params={...})
    meta -> {"from_cache": bool, "received_at": iso str, "age_hours": float, "path": str}
"""
import hashlib
import json
import time
from datetime import datetime, timezone

import requests

from .config import CACHE_DIR, USER_AGENT

MIN_GAP_SECONDS = 1.0
_last_call = {}  # service -> monotonic time of last real call

API_CALLS = []   # (service) for every live (non-cached) call; Task 7 reads this

class ServiceUnavailable(Exception):
    """Raised when a live call fails and there is no cached copy."""


def _key(method, url, params, body):
    raw = json.dumps([method, url, params or {}, body or {}], sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _path(service, key):
    d = CACHE_DIR / service
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{key}.json"


def _throttle(service):
    last = _last_call.get(service)
    if last is not None:
        wait = MIN_GAP_SECONDS - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
    _last_call[service] = time.monotonic()


def _meta(record, path, from_cache):
    received = datetime.fromisoformat(record["received_at"])
    age = (datetime.now(timezone.utc) - received).total_seconds() / 3600
    return {"from_cache": from_cache, "received_at": record["received_at"],
            "age_hours": round(age, 2), "path": str(path)}


def _request(service, method, url, params=None, body=None, headers=None,
             refresh=False, timeout=60, redact=()):
    """refresh=True forces a live call (e.g. the live hotel search in the demo);
    if that live call fails, the cached copy is returned and meta says so."""
    # never let secrets into the cache key or the saved file
    safe_params = {k: v for k, v in (params or {}).items() if k not in redact}
    key = _key(method, url, safe_params, body)
    path = _path(service, key)

    if path.exists() and not refresh:
        record = json.loads(path.read_text())
        return record["response"], _meta(record, path, True)

    hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
    try:
        _throttle(service)
        if isinstance(body, str):   # e.g. an Overpass QL query sent as form data
            r = requests.request(method, url, params=params, data={"data": body},
                                 headers=hdrs, timeout=timeout)
        else:                       # JSON body (LLM chat requests) or plain GET
            r = requests.request(method, url, params=params, json=body,
                                 headers=hdrs, timeout=timeout)
        r.raise_for_status()
        response = r.json()
    except Exception as e:  # network error, timeout, HTTP error, bad JSON
        if path.exists():
            record = json.loads(path.read_text())
            meta = _meta(record, path, True)
            meta["live_error"] = str(e)
            return record["response"], meta
        raise ServiceUnavailable(f"{service} unavailable and no cached copy: {e}") from e

    record = {"received_at": datetime.now(timezone.utc).isoformat(),
              "service": service, "method": method, "url": url,
              "params": safe_params, "response": response}
    API_CALLS.append(service)
    path.write_text(json.dumps(record))
    return response, _meta(record, path, False)


def cached_get(service, url, params=None, headers=None, refresh=False, timeout=60, redact=()):
    return _request(service, "GET", url, params=params, headers=headers,
                    refresh=refresh, timeout=timeout, redact=redact)


def cached_post(service, url, body, headers=None, refresh=False, timeout=120):
    return _request(service, "POST", url, body=body, headers=headers,
                    refresh=refresh, timeout=timeout)
