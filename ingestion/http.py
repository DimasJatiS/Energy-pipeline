"""Shared HTTP session with retries, backoff and secret redaction."""

from __future__ import annotations

import logging
import re
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

USER_AGENT = "asean-energy-pipeline/1.0 (+https://github.com/)"
_SECRET_PARAM = re.compile(r"(api_key=)[^&\s]+", re.IGNORECASE)


class SourceError(RuntimeError):
    """Raised when a source returns something we cannot use."""


def redact(text: str) -> str:
    """Strip API keys from URLs/messages before they reach logs or exceptions."""
    return _SECRET_PARAM.sub(r"\1***", text)


class _RedactFilter(logging.Filter):
    """urllib3 logs full request URLs (incl. ?api_key=) on retries; scrub them before any handler sees them."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = redact(record.getMessage()), None
        return True


def _redact_urllib3_logs() -> None:
    # Filters on a parent logger don't apply to records created on child loggers, so attach to each one.
    names = ["urllib3"] + [n for n in logging.root.manager.loggerDict if n.startswith("urllib3.")]
    for name in names:
        lg = logging.getLogger(name)
        if not any(isinstance(f, _RedactFilter) for f in lg.filters):
            lg.addFilter(_RedactFilter())


def build_session(total_retries: int = 5, backoff_factor: float = 1.5) -> requests.Session:
    _redact_urllib3_logs()
    retry = Retry(
        total=total_retries,
        backoff_factor=backoff_factor,  # 0, 1.5, 3, 6, 12s ...
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def get_json(session: requests.Session, url: str, params: dict[str, Any], timeout: int) -> Any:
    try:
        resp = session.get(url, params=params, timeout=timeout)
    except requests.RequestException as exc:  # network errors after retries
        raise SourceError(redact(f"request failed for {url}: {exc}")) from None

    if resp.status_code >= 400:
        body = redact(resp.text[:300])
        raise SourceError(f"HTTP {resp.status_code} from {redact(resp.url)}: {body}")
    try:
        return resp.json()
    except ValueError:
        raise SourceError(f"non-JSON response from {redact(resp.url)}") from None
