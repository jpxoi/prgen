from dataclasses import dataclass

from prgen.defaults import DEFAULT_MODELS, Effort, gemini_supports_effort
from prgen.http_debug import HttpDebugLog, format_usage_line


@dataclass
class GeminiProvider:
    api_key: str
    model: str = DEFAULT_MODELS["gemini"] or ""
    effort: Effort | None = None
    debug: HttpDebugLog | None = None

    def generate(self, prompt: str) -> str:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ImportError(
                "The Google GenAI SDK is not installed. Install with: pip install google-genai"
            ) from exc

        http_options = None
        if self.debug is not None:
            http_options = types.HttpOptions(
                client_args={"event_hooks": {"response": [self.debug.add_httpx_response]}},
            )

        thinking_config = None
        if self.effort and gemini_supports_effort(self.model):
            thinking_config = types.ThinkingConfig(
                thinking_level=types.ThinkingLevel(self.effort.upper())
            )

        client = genai.Client(api_key=self.api_key, http_options=http_options)
        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                max_output_tokens=8192,
                thinking_config=thinking_config,
            ),
        )
        if self.debug is not None:
            _record_gemini_usage(self.debug, response)
        return (response.text or "").strip()


def _record_gemini_usage(debug: HttpDebugLog, response: object) -> None:
    model_version = getattr(response, "model_version", None)
    if model_version:
        debug.add_note(f"model_version {model_version}")
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return
    line = format_usage_line(
        [
            ("prompt", getattr(usage, "prompt_token_count", None)),
            ("candidates", getattr(usage, "candidates_token_count", None)),
            ("thoughts", getattr(usage, "thoughts_token_count", None)),
            ("cached", getattr(usage, "cached_content_token_count", None)),
            ("total", getattr(usage, "total_token_count", None)),
        ]
    )
    if line:
        debug.add_note(line)
