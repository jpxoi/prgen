"""User-facing messages for LLM provider failures."""

from __future__ import annotations

from typing import Literal

Backend = Literal["openai", "gemini", "ollama"]


def _trim(msg: str, max_len: int = 220) -> str:
    one = " ".join(msg.split())
    if len(one) <= max_len:
        return one
    return one[: max_len - 1] + "…"


def format_provider_error(exc: BaseException, *, backend: Backend) -> str:
    """Map SDK exceptions to a short stderr-safe line (no traceback)."""
    if backend == "openai":
        return _openai_user_message(exc)
    if backend == "gemini":
        return _gemini_user_message(exc)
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


def _openai_user_message(exc: BaseException) -> str:
    try:
        import openai
    except ImportError:
        return f"OpenAI: {_trim(str(exc))}"

    if isinstance(exc, openai.AuthenticationError):
        return "OpenAI: invalid or revoked API key — check OPENAI_API_KEY."
    if isinstance(exc, openai.PermissionDeniedError):
        return "OpenAI: permission denied — account or model may not be allowed."
    if isinstance(exc, openai.RateLimitError):
        return "OpenAI: rate limited — wait and retry, or check your plan."
    if isinstance(exc, (openai.APIConnectionError, openai.APITimeoutError)):
        return "OpenAI: network error — check your connection and try again."
    if isinstance(exc, openai.NotFoundError):
        return "OpenAI: model not found — check --model / --tier."
    if isinstance(exc, openai.BadRequestError):
        return f"OpenAI: bad request — {_trim(exc.message)}"
    if isinstance(exc, openai.APIStatusError):
        sc = exc.status_code
        if sc == 401:
            return "OpenAI: unauthorized — check your API key."
        if sc == 403:
            return "OpenAI: forbidden — model or org may not allow this request."
        if sc == 404:
            return "OpenAI: not found — model or endpoint unavailable."
        if sc == 429:
            return "OpenAI: too many requests — retry after a short wait."
        if sc >= 500:
            return "OpenAI: server error — try again later."
        return f"OpenAI: HTTP {sc} — {_trim(exc.message)}"
    if isinstance(exc, openai.APIError):
        return f"OpenAI: {_trim(exc.message)}"
    return f"OpenAI: {_trim(str(exc))}"


def _gemini_user_message(exc: BaseException) -> str:
    try:
        from google.genai import errors as genai_errors
    except ImportError:
        return f"Gemini: {_trim(str(exc))}"

    if isinstance(exc, genai_errors.ClientError):
        code = getattr(exc, "code", None)
        if code in (401, 403):
            return "Gemini: API key invalid or access denied — check GOOGLE_API_KEY."
        if code == 404:
            return "Gemini: model or resource not found — check --model / --tier."
        if code == 429:
            return "Gemini: rate limited — wait and retry."
        if code is not None and 400 <= int(code) < 500:
            return f"Gemini: request failed (HTTP {code}). {_trim(str(exc))}"
    if isinstance(exc, genai_errors.ServerError):
        return "Gemini: server error — try again later."
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", "?")
        return f"Gemini: API error (HTTP {code}) — {_trim(str(exc))}"
    return f"Gemini: {_trim(str(exc))}"
