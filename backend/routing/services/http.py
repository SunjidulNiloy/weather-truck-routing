"""Shared HTTP session for the third-party APIs."""

from __future__ import annotations

import logging
import time

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)


class UpstreamError(Exception):
    """A third-party API failed or returned something unusable."""

    def __init__(self, service: str, message: str, status: int | None = None):
        super().__init__(f"{service}: {message}")
        self.service = service
        self.message = message
        self.status = status


_session: requests.Session | None = None


def session() -> requests.Session:
    global _session
    if _session is None:
        s = requests.Session()
        # Retry brief server hiccups only. A 429 is not retried and its
        # Retry-After header is ignored: Open-Meteo can ask for a wait of up
        # to an hour, which would hang the request instead of failing it.
        retry = Retry(
            total=2,
            backoff_factor=0.5,
            status_forcelist=(500, 502, 503, 504),
            allowed_methods=("GET",),
            respect_retry_after_header=False,
            raise_on_status=False,
        )
        s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
        s.mount("http://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
        s.headers["User-Agent"] = settings.HTTP_USER_AGENT
        _session = s
    return _session


def get_json(service: str, url: str, params: dict | None = None) -> object:
    started = time.monotonic()
    try:
        resp = session().get(url, params=params, timeout=(settings.HTTP_CONNECT_TIMEOUT_S, settings.HTTP_TIMEOUT_S))
    except requests.RequestException as exc:
        log.warning("%s: request failed after %.1fs (%s)", service, time.monotonic() - started, exc.__class__.__name__)
        raise UpstreamError(service, f"could not reach the service ({exc.__class__.__name__})") from exc
    log.info("%s: HTTP %s in %.1fs", service, resp.status_code, time.monotonic() - started)
    try:
        data = resp.json()
    except ValueError as exc:
        raise UpstreamError(service, f"unexpected response (HTTP {resp.status_code})") from exc
    if resp.status_code >= 400:
        reason = data.get("reason") or data.get("message") if isinstance(data, dict) else None
        log.warning("%s: HTTP %s: %s", service, resp.status_code, reason)
        if resp.status_code == 429 and not reason:
            reason = "too many requests right now, please try again in a minute"
        raise UpstreamError(service, reason or f"HTTP {resp.status_code}", resp.status_code)
    return data
