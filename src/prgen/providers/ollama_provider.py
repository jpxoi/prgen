from dataclasses import dataclass


@dataclass
class OllamaProvider:
    """Local Ollama chat; ``model`` must be set by the caller (CLI enforces ``--model``)."""

    model: str

    def generate(self, prompt: str) -> str:
        try:
            from ollama import ChatResponse, chat
        except ImportError as exc:
            raise ImportError(
                "The ollama package is not installed. Install with: pip install ollama"
            ) from exc

        response: ChatResponse = chat(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
        )
        return (response.message.content or "").strip()
