    from __future__ import annotations

from dataclasses import dataclass

from prgen.http_debug import HttpDebugLog, format_usage_line
from prgen.ui import loading, ollama_pull_with_ui


def _missing_model_error(exc: BaseException) -> bool:
    try:
        from ollama import ResponseError
    except ImportError:
        return False
    if not isinstance(exc, ResponseError):
        return False
    if exc.status_code == 404:
        return True
    err = (getattr(exc, "error", None) or str(exc)).lower()
    return "not found" in err or "try pulling" in err


@dataclass
class OllamaProvider:
    model: str
    pull_if_missing: bool = False
    debug: HttpDebugLog | None = None

    def generate(self, prompt: str) -> str:
        try:
            from ollama import ChatResponse, Client, ResponseError, chat
        except ImportError as exc:
            raise ImportError(
                "The ollama package is not installed. Install with: pip install ollama"
            ) from exc

        messages = [{"role": "user", "content": prompt}]
        client: Client | None = None
        if self.debug is not None:
            client = Client(event_hooks={"response": [self.debug.add_httpx_response]})

        def run_chat() -> str:
            if client is not None:
                response: ChatResponse = client.chat(model=self.model, messages=messages)
            else:
                response = chat(model=self.model, messages=messages)
            if self.debug is not None:
                _record_ollama_usage(self.debug, response)
            return (response.message.content or "").strip()

        try:
            with loading(model=self.model):
                return run_chat()
        except ResponseError as exc:
            if not self.pull_if_missing or not _missing_model_error(exc):
                raise
            ollama_pull_with_ui(self.model)
            with loading(model=self.model):
                return run_chat()


def _ns_to_seconds(value: object) -> str | None:
    if not isinstance(value, int | float):
        return None
    return f"{value / 1_000_000_000:.2f}s"


def _record_ollama_usage(debug: HttpDebugLog, response: object) -> None:
    line = format_usage_line(
        [
            ("prompt", getattr(response, "prompt_eval_count", None)),
            ("eval", getattr(response, "eval_count", None)),
            ("duration", _ns_to_seconds(getattr(response, "total_duration", None))),
        ]
    )
    if line:
        debug.add_note(line)
