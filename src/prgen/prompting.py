import re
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


_PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")


def _tidy_template(template: str) -> str:
    """Clean up prgen's own prompt text: trailing spaces and runs of blank lines.

    Only the template is tidied. Line breaks are kept, since the bullets and the example
    output structure rely on them.
    """
    lines = [line.rstrip() for line in template.strip().splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


def build_prompt(
    template: str,
    diff: str,
    commits: str,
    additional_context: str,
    omitted_files: list[str] | None = None,
) -> str:
    """Fill the template. Diff, commits and context are inserted verbatim (no reflowing):
    the model needs the diff's line structure to tell added (+) from removed (-) lines.

    Placeholders are replaced in a single pass, so `{{...}}` text inside the diff itself
    (e.g. a change to this template) is never substituted.
    """
    values = {
        "DIFF": diff.strip("\n") or "No diff provided.",
        "COMMITS": commits.strip("\n") or "No commits provided.",
        "OMITTED_FILES_SECTION": _omitted_files_section(omitted_files).strip("\n"),
        "ADDITIONAL_CONTEXT": additional_context.strip() or "none",
    }
    # Drop the lines of empty placeholders before tidying, so they leave no gap, and
    # without touching the inserted diff/commit text afterwards.
    for name, value in values.items():
        if not value:
            template = re.sub(rf"(?m)^[ \t]*\{{\{{{name}\}}\}}[ \t]*\n?", "", template)
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), _tidy_template(template))
