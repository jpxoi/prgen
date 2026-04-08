from __future__ import annotations

from dataclasses import dataclass

from openai import OpenAI


@dataclass
class OpenAIProvider:
    api_key: str
    model: str = "gpt-5.4-mini"

    def generate(self, prompt: str) -> str:
        client = OpenAI(api_key=self.api_key)

        response = client.responses.create(
            model=self.model,
            input=prompt,
            temperature=0.2,
            max_output_tokens=1200,
            store=False,
        )

        return response.output_text.strip()