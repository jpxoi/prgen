from dataclasses import dataclass

from prgen.defaults import OPENAI_MODELS


@dataclass
class OpenAIProvider:
    api_key: str
    model: str = OPENAI_MODELS["default"]

    def generate(self, prompt: str) -> str:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError(
                "The OpenAI SDK is not installed. Install with: pip install openai"
            ) from exc

        client = OpenAI(api_key=self.api_key)

        response = client.responses.create(
            model=self.model,
            input=prompt,
            temperature=0.2,
            max_output_tokens=8192,
            store=False,
        )

        return response.output_text.strip()
