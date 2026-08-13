"""Collect and print HTTP response headers for `--verbose` (rate limits, request id)."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any

# Response headers we surface first (OpenAI rate-limit + request id).
_PRIORITY_HEADERS = (
    "retry-after",
    "x-request-id",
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


@dataclass(frozen=True)
class HttpExchange:
    method: str
    url: str
    status_code: int
    headers: tuple[tuple[str, str], ...]


class HttpDebugLog:
    """Accumulate HTTP exchanges (including SDK retries) and print them later."""

    def __init__(self) -> None:
        self.exchanges: list[HttpExchange] = []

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


def sanitize_headers(headers: Any) -> tuple[tuple[str, str], ...]:
    items: list[tuple[str, str]] = []
    try:
        pairs = headers.items()
    except Exception:
        return ()
    for key, value in pairs:
        name = str(key)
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
    url = str(getattr(request, "url", None) or getattr(response, "url", "") or "")
    return HttpExchange(
        method=method,
        url=url,
        status_code=status_code,
        headers=sanitize_headers(headers),
    )
