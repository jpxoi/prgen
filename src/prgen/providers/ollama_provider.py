from dataclasses import dataclass

from ollama import ChatResponse, chat


@dataclass
class OllamaProvider:
    api_key: str
    model: str = "llama3.1:8b"  # Change to gemma 4 later

    def generate(self, prompt: str) -> str:
        response: ChatResponse = chat(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.message.content or ""
