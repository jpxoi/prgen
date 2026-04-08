from __future__ import annotations

import argparse
import os
import platform
import re
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from dotenv import load_dotenv

from prgen.defaults import ModelTier, model_for_tier
from prgen.git_utils import GitRefError, get_commits, get_diff, git_repo_root, verify_base_ref
from prgen.prompting import build_prompt, load_prompt_template
from prgen.providers.gemini_provider import GeminiProvider
from prgen.providers.openai_provider import OpenAIProvider
from prgen.ui import copy_to_clipboard_macos, format_pr_stdout, loading


def _prog_version() -> str:
    try:
        return version("prgen")
    except PackageNotFoundError:
        return "0.0.0"


class _HelpFormatter(argparse.ArgumentDefaultsHelpFormatter):
    """Show default values in help text."""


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


def _confirm_empty_on_tty(base: str) -> bool:
    try:
        line = input(f"No commits or file changes vs {base}. Continue anyway? [y/N]: ")
    except EOFError:
        return False
    return line.strip().lower() in ("y", "yes")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a pull request title and body from the current branch's commits "
            "and diff against a base ref."
        ),
        formatter_class=_HelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {_prog_version()}",
    )

    git_grp = parser.add_argument_group("git")
    git_grp.add_argument(
        "-C",
        "--repo",
        type=Path,
        metavar="PATH",
        default=None,
        help="Run git in this directory (default: current working directory).",
    )
    git_grp.add_argument(
        "--base",
        default="origin/main",
        help="Merge base ref to compare against HEAD (see git diff A...B).",
    )
    git_grp.add_argument(
        "--allow-empty",
        action="store_true",
        help="Allow generating when there is no diff and no new commits vs base (non-interactive).",
    )

    model_grp = parser.add_argument_group("model")
    model_grp.add_argument(
        "--provider",
        choices=("auto", "openai", "gemini"),
        default="auto",
        help="LLM backend (auto: Gemini if GEMINI_API_KEY / GOOGLE_API_KEY, else OpenAI).",
    )
    model_grp.add_argument(
        "--tier",
        choices=("default", "pro"),
        default="default",
        metavar="TIER",
        help="Preset: default=efficient, pro=strongest (see prgen.defaults).",
    )
    model_grp.add_argument(
        "--model",
        default=None,
        metavar="ID",
        help="Exact model id (overrides --tier).",
    )

    parser.add_argument(
        "--context",
        default="none",
        metavar="TEXT",
        help="Extra instructions or context for the prompt.",
    )

    clip = parser.add_mutually_exclusive_group()
    clip.add_argument(
        "--copy-title",
        action="store_true",
        help="Copy only the generated title to the clipboard (macOS).",
    )
    clip.add_argument(
        "--copy-body",
        action="store_true",
        help="Copy only the generated description (body) to the clipboard (macOS).",
    )

    args = parser.parse_args()

    if (args.copy_title or args.copy_body) and platform.system() != "Darwin":
        print("prgen: clipboard flags are only available on macOS.", file=sys.stderr)
        return 1

    git_cwd: Path | None = None
    if args.repo is not None:
        try:
            git_cwd = git_repo_root(args.repo)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        load_dotenv(git_cwd / ".env")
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
        try:
            verify_base_ref(args.base, cwd=git_cwd)
        except GitRefError as exc:
            print(f"prgen: {exc}", file=sys.stderr)
            return 1

        diff = get_diff(args.base, cwd=git_cwd)
        commits = get_commits(args.base, cwd=git_cwd)

        if not diff and not commits:
            if args.allow_empty:
                pass
            elif sys.stdin.isatty():
                if not _confirm_empty_on_tty(args.base):
                    print("Aborted.", file=sys.stderr)
                    return 1
            else:
                print(
                    f"No commits or file changes vs {args.base}. "
                    "Use --allow-empty to generate anyway, or fix --base.",
                    file=sys.stderr,
                )
                return 1

        template = load_prompt_template()
        prompt = build_prompt(
            template=template,
            diff=diff,
            commits=commits,
            additional_context=args.context,
        )

        with loading():
            if backend == "openai":
                output = OpenAIProvider(api_key=api_key, model=model).generate(prompt)
            else:
                output = GeminiProvider(api_key=api_key, model=model).generate(prompt)

        summary = extract_tag(output, "summary")
        body = extract_tag(output, "body")

        has_parts = bool(summary and body)
        formatted = format_pr_stdout(
            summary if has_parts else None,
            body if has_parts else None,
            output,
        )
        sys.stdout.write(formatted)
        if formatted and not formatted.endswith("\n"):
            sys.stdout.write("\n")

        if args.copy_title or args.copy_body:
            if not has_parts:
                print(
                    "prgen: could not parse <summary>/<body>; nothing to copy.",
                    file=sys.stderr,
                )
                return 1
            try:
                if args.copy_title:
                    copy_to_clipboard_macos(summary or "")
                    print("Copied title to clipboard.", file=sys.stderr)
                else:
                    copy_to_clipboard_macos(body or "")
                    print("Copied description to clipboard.", file=sys.stderr)
            except OSError as exc:
                print(f"prgen: clipboard: {exc}", file=sys.stderr)
                return 1

        return 0

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
