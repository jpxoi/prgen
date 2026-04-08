from dataclasses import dataclass

from prgen.defaults import GEMINI_MODELS


@dataclass
class GeminiProvider:
    api_key: str
    model: str = GEMINI_MODELS["default"]

    def generate(self, prompt: str) -> str:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ImportError(
                "The Google GenAI SDK is not installed. Install with: pip install google-genai"
            ) from exc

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
