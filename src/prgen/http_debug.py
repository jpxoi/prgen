"""Collect and print HTTP response headers for `--verbose` (rate limits, request id)."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Response headers we surface first (rate-limit + request id).
_PRIORITY_HEADERS = (
    "retry-after",
    "x-request-id",
    "x-goog-request-id",
    "openai-processing-ms",
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-reset-requests",
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-tokens",
    "x-ratelimit-limit-project-tokens",
    "x-ratelimit-remaining-project-tokens",
    "x-ratelimit-reset-project-tokens",
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
    "x-ratelimit-reset",
)

_REDACT_HEADERS = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "set-cookie",
        "x-api-key",
        "api-key",
        "x-goog-api-key",
    }
)

_REDACT_QUERY = frozenset({"key", "api_key", "access_token", "token"})

# Transport / CORS noise; keep rate-limit, request id, org, timing, cf-ray.
_SKIP_HEADERS = frozenset(
    {
        "access-control-allow-origin",
        "access-control-expose-headers",
        "alt-svc",
        "cf-cache-status",
        "connection",
        "content-encoding",
        "content-length",
        "content-type",
        "server",
        "set-cookie",
        "strict-transport-security",
        "transfer-encoding",
        "vary",
        "x-content-type-options",
        "x-frame-options",
        "x-xss-protection",
    }
)


@dataclass(frozen=True)
class HttpExchange:
    method: str
    url: str
    status_code: int
    headers: tuple[tuple[str, str], ...]


@dataclass
class HttpDebugLog:
    """Accumulate HTTP exchanges (including SDK retries) and print them later."""

    exchanges: list[HttpExchange] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def add_note(self, line: str) -> None:
        text = line.strip()
        if text:
            self.notes.append(text)

    def add_httpx_response(self, response: object) -> None:
        """httpx event-hook callback: record one response (headers only)."""
        exchange = _exchange_from_response(response)
        if exchange is None:
            return
        if self.exchanges and self.exchanges[-1] == exchange:
            return
        self.exchanges.append(exchange)

    def add_exception(self, exc: BaseException) -> None:
        """Record headers from an SDK error if the hook did not already see them."""
        response = getattr(exc, "response", None)
        if response is None:
            return
        self.add_httpx_response(response)


def format_usage_line(pairs: list[tuple[str, object]]) -> str | None:
    parts: list[str] = []
    for key, value in pairs:
        if value is None or value == "":
            continue
        parts.append(f"{key}={value}")
    if not parts:
        return None
    return "usage " + " ".join(parts)


def response_header(exc: BaseException, name: str) -> str | None:
    """Read a response header from an SDK exception (case-insensitive)."""
    response = getattr(exc, "response", None)
    if response is None:
        return None
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    wanted = name.lower()
    getter = getattr(headers, "get", None)
    if callable(getter):
        try:
            value = getter(name)
        except Exception:
            value = None
        if value is not None:
            text = str(value).strip()
            if text:
                return text
    try:
        pairs = headers.items()
    except Exception:
        return None
    for key, value in pairs:
        if str(key).lower() == wanted:
            text = str(value).strip()
            return text or None
    return None


def print_http_debug(log: HttpDebugLog) -> None:
    for note in log.notes:
        print(f"prgen: {note}", file=sys.stderr)
    if not log.exchanges:
        return
    for exchange in log.exchanges:
        loc = " ".join(part for part in (exchange.method, exchange.url) if part)
        if loc:
            print(f"prgen: HTTP {exchange.status_code} {loc}", file=sys.stderr)
        else:
            print(f"prgen: HTTP {exchange.status_code}", file=sys.stderr)
        for name, value in exchange.headers:
            print(f"  {name}: {value}", file=sys.stderr)


def sanitize_url(url: str) -> str:
    parts = urlsplit(url)
    if not parts.query:
        return url
    pairs: list[tuple[str, str]] = []
    changed = False
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key.lower() in _REDACT_QUERY:
            pairs.append((key, "REDACTED"))
            changed = True
        else:
            pairs.append((key, value))
    if not changed:
        return url
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(pairs), parts.fragment))


def sanitize_headers(headers: Any) -> tuple[tuple[str, str], ...]:
    items: list[tuple[str, str]] = []
    try:
        pairs = headers.items()
    except Exception:
        return ()
    for key, value in pairs:
        name = str(key)
        if name.lower() in _SKIP_HEADERS:
            continue
        text = str(value)
        if name.lower() in _REDACT_HEADERS:
            text = "<redacted>"
        items.append((name, text))
    return tuple(_sort_headers(items))


def _sort_headers(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    priority = {name: index for index, name in enumerate(_PRIORITY_HEADERS)}

    def key(item: tuple[str, str]) -> tuple[int, str]:
        lower = item[0].lower()
        if lower in priority:
            return (0, f"{priority[lower]:02d}")
        return (1, lower)

    return sorted(items, key=key)


def _exchange_from_response(response: object) -> HttpExchange | None:
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    raw_status = getattr(response, "status_code", None)
    try:
        status_code = int(raw_status) if raw_status is not None else 0
    except (TypeError, ValueError):
        status_code = 0
    request = getattr(response, "request", None)
    method = str(getattr(request, "method", "") or "")
    url = sanitize_url(str(getattr(request, "url", None) or getattr(response, "url", "") or ""))
    return HttpExchange(
        method=method,
        url=url,
        status_code=status_code,
        headers=sanitize_headers(headers),
    )
