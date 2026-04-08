from __future__ import annotations

from dataclasses import dataclass

from google import genai
from google.genai import types

from prgen.defaults import DEFAULT_GEMINI_MODEL


@dataclass
class GeminiProvider:
    api_key: str
    model: str = DEFAULT_GEMINI_MODEL

    def generate(self, prompt: str) -> str:
        client = genai.Client(api_key=self.api_key)
        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.2,
                max_output_tokens=8192,
            ),
        )
        return (response.text or "").strip()
