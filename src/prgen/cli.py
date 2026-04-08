from __future__ import annotations

import argparse
import os
import re
import sys

from dotenv import load_dotenv

from prgen.git_utils import get_commits, get_diff
from prgen.prompting import build_prompt, load_prompt_template
from prgen.providers.openai_provider import OpenAIProvider


def extract_tag(text: str, tag: str) -> str | None:
    match = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate PR title and body from git diff.")
    parser.add_argument("--base", default="origin/main", help="Base branch to compare against")
    parser.add_argument("--context", default="none", help="Optional additional context")
    parser.add_argument("--model", default="gpt-5.4", help="OpenAI model to use")
    args = parser.parse_args()

    load_dotenv()

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("Missing OPENAI_API_KEY in environment or .env", file=sys.stderr)
        return 1

    try:
        diff = get_diff(args.base)
        commits = get_commits(args.base)

        if not diff and not commits:
            print("No diff or commits found against base branch.", file=sys.stderr)
            return 1

        template = load_prompt_template()
        prompt = build_prompt(
            template=template,
            diff=diff,
            commits=commits,
            additional_context=args.context,
        )

        provider = OpenAIProvider(api_key=api_key, model=args.model)
        output = provider.generate(prompt)

        summary = extract_tag(output, "summary")
        body = extract_tag(output, "body")

        if summary and body:
            print(f"TITLE:\n{summary}\n")
            print(f"BODY:\n{body}")
        else:
            print(output)

        return 0

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1