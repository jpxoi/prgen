from dataclasses import dataclass

from openai import OpenAI

from prgen.defaults import OPENAI_MODELS


@dataclass
class OpenAIProvider:
    api_key: str
    model: str = OPENAI_MODELS["default"]

    def generate(self, prompt: str) -> str:
        client = OpenAI(api_key=self.api_key)

        response = client.responses.create(
            model=self.model,
            input=prompt,
            temperature=0.2,
            max_output_tokens=8192,
            store=False,
        )

        return response.output_text.strip()
