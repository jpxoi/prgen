from __future__ import annotations

import sys
from dataclasses import dataclass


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


def _pull_model(model: str) -> None:
    """Stream pull progress to stderr (first run can be large / slow)."""
    from ollama import pull

    print(
        f"prgen: pulling Ollama model {model!r} (first download can be large; Ctrl+C to abort)…",
        file=sys.stderr,
        flush=True,
    )
    last_status = ""
    for prog in pull(model, stream=True):
        st = getattr(prog, "status", None) or ""
        if st and st != last_status:
            last_status = st
            print(f"prgen: ollama: {st}", file=sys.stderr, flush=True)


@dataclass
class OllamaProvider:
    model: str
    pull_if_missing: bool = False

    def generate(self, prompt: str) -> str:
        try:
            from ollama import ChatResponse, ResponseError, chat
        except ImportError as exc:
            raise ImportError(
                "The ollama package is not installed. Install with: pip install ollama"
            ) from exc

        messages = [{"role": "user", "content": prompt}]

        def run_chat() -> str:
            response: ChatResponse = chat(model=self.model, messages=messages)
            return (response.message.content or "").strip()

        try:
            return run_chat()
        except ResponseError as exc:
            if not self.pull_if_missing or not _missing_model_error(exc):
                raise
            _pull_model(self.model)
            return run_chat()
