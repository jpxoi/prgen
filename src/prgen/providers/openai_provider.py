from dataclasses import dataclass

from prgen.defaults import OPENAI_MODELS
from prgen.http_debug import HttpDebugLog, format_usage_line


@dataclass
class OpenAIProvider:
    api_key: str
    model: str = OPENAI_MODELS["default"]
    debug: HttpDebugLog | None = None

    def generate(self, prompt: str) -> str:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError(
                "The OpenAI SDK is not installed. Install with: pip install openai"
            ) from exc

        http_client = None
        if self.debug is not None:
            from openai import DefaultHttpxClient

            http_client = DefaultHttpxClient(
                event_hooks={"response": [self.debug.add_httpx_response]},
            )

        try:
            client = OpenAI(api_key=self.api_key, http_client=http_client)
            response = client.responses.create(
                model=self.model,
                input=prompt,
                max_output_tokens=8192,
            )
            if self.debug is not None:
                _record_openai_usage(self.debug, response)
            return response.output_text.strip()
        finally:
            if http_client is not None:
                http_client.close()


def _record_openai_usage(debug: HttpDebugLog, response: object) -> None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return
    input_details = getattr(usage, "input_tokens_details", None)
    output_details = getattr(usage, "output_tokens_details", None)
    line = format_usage_line(
        [
            ("input", getattr(usage, "input_tokens", None)),
            ("output", getattr(usage, "output_tokens", None)),
            ("total", getattr(usage, "total_tokens", None)),
            ("cached", getattr(input_details, "cached_tokens", None)),
            ("reasoning", getattr(output_details, "reasoning_tokens", None)),
        ]
    )
    if line:
        debug.add_note(line)
