from importlib.resources import files


def load_prompt_template() -> str:
    return (
        files("prgen")
        .joinpath("prompts")
        .joinpath("pr_description.txt")
        .read_text(encoding="utf-8")
    )


# Added to the prompt only when lockfiles were left out of the diff.
_OMITTED_FILES_SECTION = """
These files also changed, but their contents were left out of the diff because they are \
generated dependency lockfiles. Treat them only as a sign that dependencies were added, \
removed, or updated (the manifest changes in the diff show which), and don't describe \
their contents:

<~~omitted-files~~>
{files}
</~~omitted-files~~>
"""


def _omitted_files_section(omitted_files: list[str] | None) -> str:
    if not omitted_files:
        return ""
    return _OMITTED_FILES_SECTION.format(files=", ".join(omitted_files))


def build_prompt(
    template: str,
    diff: str,
    commits: str,
    additional_context: str,
    omitted_files: list[str] | None = None,
) -> str:
    prompt = (
        template.replace("{{DIFF}}", diff or "No diff provided.")
        .replace("{{COMMITS}}", commits or "No commits provided.")
        .replace("{{OMITTED_FILES_SECTION}}", _omitted_files_section(omitted_files))
        .replace("{{ADDITIONAL_CONTEXT}}", additional_context or "none")
    )

    return " ".join(prompt.split())
