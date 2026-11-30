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


# Added only when --context is given.
_ADDITIONAL_CONTEXT_SECTION = """
Now, use this context from the author to understand the motivation behind the changes \
and any relevant background information:

<~~additional-context~~>
{context}
</~~additional-context~~>
"""


def _additional_context_section(context: str) -> str:
    text = context.strip()
    # "none" was the CLI default before 0.5; treat it as "not given".
    if not text or text.lower() == "none":
        return ""
    return _ADDITIONAL_CONTEXT_SECTION.format(context=text)


# Added only when the repository has a pull request template.
_PR_TEMPLATE_SECTION = """
The repository has a pull request template ({path}). Structure the description (the \
<body>) with this template instead of the generic structure from step 4: keep its \
headings, order, and checklists, and fill each section from the changes. Only check a \
checklist item when the changes clearly satisfy it. Remove HTML comments and placeholder \
text, and write "N/A" in sections that don't apply. The title rules above still apply.

<~~pr-template~~>
{text}
</~~pr-template~~>
"""


def _pr_template_section(pr_template: tuple[str, str] | None) -> str:
    if pr_template is None:
        return ""
    path, text = pr_template
    return _PR_TEMPLATE_SECTION.format(path=path, text=text.strip())


_PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")


def _tidy_template(template: str) -> str:
    """Clean up prgen's own prompt text: trailing spaces and runs of blank lines.

    Only the template is tidied. Line breaks are kept, since the bullets and the example
    output structure rely on them.
    """
    lines = [line.rstrip() for line in template.strip().splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


# Added only for a non-English output language.
_LANGUAGES = {
    "es": ("Spanish", "Agrega, Corrige, Actualiza, Elimina"),
    "fr": ("French", "Ajoute, Corrige, Met à jour, Supprime"),
}

_LANGUAGE_SECTION = """
Write the title and description in {name}. Apply the tense rules above using {name} \
verbs in the third-person singular present (e.g. {verbs}). Keep code identifiers, file \
names, commands, and established technical terms as they are, and keep the headings of a \
repository pull request template exactly as written. The <summary> and <body> tags stay \
in English.
"""


def _language_section(lang: str) -> str:
    if lang not in _LANGUAGES:
        return ""
    name, verbs = _LANGUAGES[lang]
    return _LANGUAGE_SECTION.format(name=name, verbs=verbs)


def build_prompt(
    template: str,
    diff: str,
    commits: str,
    additional_context: str,
    omitted_files: list[str] | None = None,
    pr_template: tuple[str, str] | None = None,
    lang: str = "en",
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
        "ADDITIONAL_CONTEXT_SECTION": _additional_context_section(additional_context).strip("\n"),
        "PR_TEMPLATE_SECTION": _pr_template_section(pr_template).strip("\n"),
        "LANGUAGE_SECTION": _language_section(lang).strip("\n"),
    }
    # Drop the lines of empty placeholders before tidying, so they leave no gap, and
    # without touching the inserted diff/commit text afterwards.
    for name, value in values.items():
        if not value:
            template = re.sub(rf"(?m)^[ \t]*\{{\{{{name}\}}\}}[ \t]*\n?", "", template)
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), _tidy_template(template))
