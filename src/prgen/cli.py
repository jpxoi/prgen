import argparse
import os
import re
import sys

from dotenv import load_dotenv

from prgen.defaults import ModelTier, model_for_tier
from prgen.git_utils import get_commits, get_diff
from prgen.prompting import build_prompt, load_prompt_template
from prgen.providers.gemini_provider import GeminiProvider
from prgen.providers.openai_provider import OpenAIProvider


def extract_tag(text: str, tag: str) -> str | None:
    match = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else None


def resolve_credentials(
    provider: str,
) -> tuple[str, str]:
    """Return (backend, api_key). Raises ValueError if misconfigured."""
    openai_key = os.getenv("OPENAI_API_KEY")
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

    if provider == "openai":
        if not openai_key:
            raise ValueError("OPENAI_API_KEY is required for --provider openai")
        return "openai", openai_key
    if provider == "gemini":
        if not gemini_key:
            raise ValueError("GEMINI_API_KEY or GOOGLE_API_KEY is required for --provider gemini")
        return "gemini", gemini_key

    if gemini_key:
        return "gemini", gemini_key
    if openai_key:
        return "openai", openai_key
    raise ValueError(
        "No API key found. Set OPENAI_API_KEY and/or GEMINI_API_KEY (or GOOGLE_API_KEY)."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate PR title and body from git diff.")
    parser.add_argument("--base", default="origin/main", help="Base branch to compare against")
    parser.add_argument("--context", default="none", help="Optional additional context")
    parser.add_argument(
        "--provider",
        choices=("auto", "openai", "gemini"),
        default="auto",
        help="LLM backend (auto prefers Gemini when GEMINI_API_KEY is set, else OpenAI)",
    )
    parser.add_argument(
        "--tier",
        choices=("default", "pro", "fast"),
        default="default",
        metavar="TIER",
        help=(
            "Model preset: default=balanced (not max reasoning), pro=strongest, "
            "fast=Flash/Mini-class"
        ),
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Model id (overrides --tier; presets are defined in prgen.defaults)",
    )
    args = parser.parse_args()

    load_dotenv()

    try:
        backend, api_key = resolve_credentials(args.provider)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    tier: ModelTier = args.tier
    if args.model is not None:
        model = args.model
    else:
        model = model_for_tier(
            "openai" if backend == "openai" else "gemini",
            tier,
        )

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

        if backend == "openai":
            output = OpenAIProvider(api_key=api_key, model=model).generate(prompt)
        else:
            output = GeminiProvider(api_key=api_key, model=model).generate(prompt)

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
