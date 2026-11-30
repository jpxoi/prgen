"""User-facing messages for LLM provider failures."""

from __future__ import annotations

from typing import Literal

from prgen.http_debug import response_header

Backend = Literal["openai", "gemini", "ollama", "claude", "codex"]


def _trim(msg: str, max_len: int = 220) -> str:
    one = " ".join(msg.split())
    if len(one) <= max_len:
        return one
    return one[: max_len - 1] + "…"


def format_provider_error(exc: BaseException, *, backend: Backend, verbose: bool = False) -> str:
    """Map SDK exceptions to a short stderr-safe line (no traceback)."""
    if backend == "openai":
        return _openai_user_message(exc, verbose=verbose)
    if backend == "gemini":
        return _gemini_user_message(exc, verbose=verbose)
    if backend in ("claude", "codex"):
        label = "Claude Code" if backend == "claude" else "Codex"
        return f"{label} CLI: {_trim(str(exc), 2000 if verbose else 400)}"
    return _ollama_user_message(exc)


def _ollama_user_message(exc: BaseException) -> str:
    try:
        from ollama import RequestError, ResponseError
    except ImportError:
        return f"Ollama: {_trim(str(exc))}"

    if isinstance(exc, RequestError):
        return f"Ollama: request failed — is `ollama serve` running? {_trim(exc.error)}"
    if isinstance(exc, ResponseError):
        if exc.status_code == 404:
            return (
                "Ollama: model not found — run `ollama pull <name>`, fix --model, "
                "or retry with --pull."
            )
        return f"Ollama: {_trim(str(exc))}"
    return f"Ollama: {_trim(str(exc))}"


def _rate_limit_hint(exc: BaseException, *, fallback: str) -> str:
    retry_after = response_header(exc, "retry-after")
    if retry_after:
        return f"OpenAI: rate limited — retry after {retry_after}s, or check your plan."
    return fallback


def _openai_user_message(exc: BaseException, *, verbose: bool = False) -> str:
    detail_len = 2000 if verbose else 220
    try:
        import openai
    except ImportError:
        return f"OpenAI: {_trim(str(exc), detail_len)}"

    if isinstance(exc, openai.AuthenticationError):
        return "OpenAI: invalid or revoked API key — check OPENAI_API_KEY."
    if isinstance(exc, openai.PermissionDeniedError):
        return "OpenAI: permission denied — account or model may not be allowed."
    if isinstance(exc, openai.RateLimitError):
        msg = _rate_limit_hint(
            exc, fallback="OpenAI: rate limited — wait and retry, or check your plan."
        )
        if verbose and exc.message:
            return f"{msg} {_trim(exc.message, detail_len)}"
        return msg
    if isinstance(exc, (openai.APIConnectionError, openai.APITimeoutError)):
        return "OpenAI: network error — check your connection and try again."
    if isinstance(exc, openai.NotFoundError):
        return "OpenAI: model not found — check --model / --tier."
    if isinstance(exc, openai.BadRequestError):
        return f"OpenAI: bad request — {_trim(exc.message, detail_len)}"
    if isinstance(exc, openai.APIStatusError):
        sc = exc.status_code
        if sc == 401:
            return "OpenAI: unauthorized — check your API key."
        if sc == 403:
            return "OpenAI: forbidden — model or org may not allow this request."
        if sc == 404:
            return "OpenAI: not found — model or endpoint unavailable."
        if sc == 429:
            msg = _rate_limit_hint(
                exc, fallback="OpenAI: too many requests — retry after a short wait."
            )
            if verbose and exc.message:
                return f"{msg} {_trim(exc.message, detail_len)}"
            return msg
        if sc >= 500:
            return "OpenAI: server error — try again later."
        return f"OpenAI: HTTP {sc} — {_trim(exc.message, detail_len)}"
    if isinstance(exc, openai.APIError):
        return f"OpenAI: {_trim(exc.message, detail_len)}"
    return f"OpenAI: {_trim(str(exc), detail_len)}"


def _gemini_user_message(exc: BaseException, *, verbose: bool = False) -> str:
    detail_len = 2000 if verbose else 220
    try:
        from google.genai import errors as genai_errors
    except ImportError:
        return f"Gemini: {_trim(str(exc), detail_len)}"

    if isinstance(exc, genai_errors.ClientError):
        code = getattr(exc, "code", None)
        if code in (401, 403):
            return "Gemini: API key invalid or access denied — check GOOGLE_API_KEY."
        if code == 404:
            return "Gemini: model or resource not found — check --model / --tier."
        if code == 429:
            retry_after = response_header(exc, "retry-after")
            msg = (
                f"Gemini: rate limited — retry after {retry_after}s."
                if retry_after
                else "Gemini: rate limited — wait and retry."
            )
            if verbose:
                return f"{msg} {_trim(str(exc), detail_len)}"
            return msg
        if code is not None and 400 <= int(code) < 500:
            return f"Gemini: request failed (HTTP {code}). {_trim(str(exc), detail_len)}"
    if isinstance(exc, genai_errors.ServerError):
        return "Gemini: server error — try again later."
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", "?")
        return f"Gemini: API error (HTTP {code}) — {_trim(str(exc), detail_len)}"
    return f"Gemini: {_trim(str(exc), detail_len)}"
