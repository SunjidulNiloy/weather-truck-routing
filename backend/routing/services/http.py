"""Shared HTTP session for the third-party APIs."""

from __future__ import annotations

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class UpstreamError(Exception):
    """A third-party API failed or returned something unusable."""

    def __init__(self, service: str, message: str):
        super().__init__(f"{service}: {message}")
        self.service = service
        self.message = message


_session: requests.Session | None = None


def session() -> requests.Session:
    global _session
    if _session is None:
        s = requests.Session()
        retry = Retry(total=2, backoff_factor=0.5, status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET",))
        s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
        s.mount("http://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
        s.headers["User-Agent"] = settings.HTTP_USER_AGENT
        _session = s
    return _session


def get_json(service: str, url: str, params: dict | None = None) -> object:
    try:
        resp = session().get(url, params=params, timeout=settings.HTTP_TIMEOUT_S)
    except requests.RequestException as exc:
        raise UpstreamError(service, f"could not reach the service ({exc.__class__.__name__})") from exc
    try:
        data = resp.json()
    except ValueError as exc:
        raise UpstreamError(service, f"unexpected response (HTTP {resp.status_code})") from exc
    if resp.status_code >= 400:
        reason = data.get("reason") or data.get("message") if isinstance(data, dict) else None
        raise UpstreamError(service, reason or f"HTTP {resp.status_code}")
    return data
