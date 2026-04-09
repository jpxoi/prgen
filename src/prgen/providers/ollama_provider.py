from __future__ import annotations

from dataclasses import dataclass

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
            with loading(model=self.model):
                return run_chat()
        except ResponseError as exc:
            if not self.pull_if_missing or not _missing_model_error(exc):
                raise
            ollama_pull_with_ui(self.model)
            with loading(model=self.model):
                return run_chat()
