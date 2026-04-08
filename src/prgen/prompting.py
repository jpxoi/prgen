from __future__ import annotations

from pathlib import Path


def load_prompt_template(path: str = "prompts/pr_description.txt") -> str:
    return Path(path).read_text(encoding="utf-8")


def build_prompt(
    template: str,
    diff: str,
    commits: str,
    additional_context: str,
) -> str:
    return (
        template.replace("{{DIFF}}", diff or "No diff provided.")
        .replace("{{COMMITS}}", commits or "No commits provided.")
        .replace("{{ADDITIONAL_CONTEXT}}", additional_context or "none")
    )