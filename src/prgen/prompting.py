from importlib.resources import files


def load_prompt_template() -> str:
    return (
        files("prgen")
        .joinpath("prompts")
        .joinpath("pr_description.txt")
        .read_text(encoding="utf-8")
    )


def build_prompt(
    template: str,
    diff: str,
    commits: str,
    additional_context: str,
) -> str:
    prompt = (
        template.replace("{{DIFF}}", diff or "No diff provided.")
        .replace("{{COMMITS}}", commits or "No commits provided.")
        .replace("{{ADDITIONAL_CONTEXT}}", additional_context or "none")
    )

    return " ".join(prompt.split())
