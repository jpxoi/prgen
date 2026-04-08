from __future__ import annotations

import argparse
import getpass
import os
import re
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from prgen.config import load_prgen_env, set_user_key, unset_user_key, user_config_path
from prgen.defaults import ModelTier, model_for_tier
from prgen.git_utils import GitRefError, get_commits, get_diff, git_repo_root, verify_base_ref
from prgen.prompting import build_prompt, load_prompt_template
from prgen.providers.gemini_provider import GeminiProvider
from prgen.providers.openai_provider import OpenAIProvider
from prgen.ui import format_pr_stdout, loading


def _prog_version() -> str:
    try:
        return version("prgen")
    except PackageNotFoundError:
        return "0.0.0"


class _HelpFormatter(argparse.ArgumentDefaultsHelpFormatter):
    """Show default values in --help."""


def _api_key_setup_hint() -> str:
    return (
        "  prgen config              → writes ~/.config/prgen/config.json\n"
        "  export OPENAI_API_KEY …  and/or  GOOGLE_API_KEY …\n"
        "Repository .env files are not read; only this JSON file and your environment."
    )


def extract_tag(text: str, tag: str) -> str | None:
    match = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else None


def run_interactive_config() -> int:
    """Prompt for OPENAI_API_KEY and GOOGLE_API_KEY; write ~/.config/prgen/config.json."""
    if not sys.stdin.isatty():
        print("prgen: `config` needs an interactive terminal (stdin is not a TTY).", file=sys.stderr)
        return 1

    print(
        "Enter API keys (hidden). Leave blank to skip a line.\n",
        file=sys.stderr,
    )
    prompts: list[tuple[str, str]] = [
        ("OPENAI_API_KEY", "OpenAI"),
        ("GOOGLE_API_KEY", "Google AI / Gemini"),
    ]
    to_save: dict[str, str] = {}
    for env_key, label in prompts:
        try:
            line = getpass.getpass(f"{label}: ")
        except EOFError:
            print("\nAborted.", file=sys.stderr)
            return 1
        value = line.strip()
        if value:
            to_save[env_key] = value

    if not to_save:
        print("No keys saved (all lines were empty).", file=sys.stderr)
        return 0

    try:
        for key, value in to_save.items():
            set_user_key(key, value)
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1

    print(
        f"Saved {len(to_save)} key(s) to {user_config_path()}",
        file=sys.stderr,
    )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="prgen",
        description=(
            "Summarize the current branch vs --base into a PR title and description "
            "(from git diff and commit messages)."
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
        help="Run git commands in this directory (default: cwd).",
    )
    git_grp.add_argument(
        "--base",
        default="origin/main",
        help="Ref for git diff/log vs HEAD (see git diff BASE...HEAD).",
    )

    model_grp = parser.add_argument_group("model")
    model_grp.add_argument(
        "--provider",
        choices=("auto", "openai", "gemini"),
        default="auto",
        help="LLM API: openai, gemini, or auto (GOOGLE_API_KEY wins over OPENAI if both set).",
    )
    model_grp.add_argument(
        "--tier",
        choices=("default", "pro"),
        default="default",
        metavar="TIER",
        help="Model preset (default | pro; see prgen.defaults).",
    )
    model_grp.add_argument(
        "--model",
        default=None,
        metavar="ID",
        help="Override model id (ignores --tier).",
    )

    parser.add_argument(
        "--context",
        default="none",
        metavar="TEXT",
        help="Extra text merged into the prompt.",
    )

    sub = parser.add_subparsers(
        dest="cmd",
        required=False,
        metavar="COMMAND",
        help="config — store API keys in ~/.config/prgen/config.json",
    )
    p_cfg = sub.add_parser(
        "config",
        prog="prgen config",
        description=(
            "API keys live in ~/.config/prgen/config.json. "
            "Run `prgen config` with no subcommand to enter them interactively."
        ),
        formatter_class=_HelpFormatter,
    )
    cfg_sub = p_cfg.add_subparsers(
        dest="cfg_action",
        required=False,
        metavar="ACTION",
        help="set | unset | path (omit = interactive)",
    )

    p_set = cfg_sub.add_parser("set", help="Set KEY in the JSON config file")
    p_set.add_argument("key", help="OPENAI_API_KEY or GOOGLE_API_KEY")
    p_set.add_argument(
        "value",
        help="Secret, or '-' to read from stdin",
    )

    p_unset = cfg_sub.add_parser("unset", help="Remove KEY from the JSON config file")
    p_unset.add_argument("key")

    cfg_sub.add_parser("path", help="Print the JSON config file path")

    return parser


def _dispatch_config(args: argparse.Namespace) -> int:
    """Handle prgen config [ACTION]. No ACTION => interactive."""
    if getattr(args, "cfg_action", None) is None:
        return run_interactive_config()

    try:
        if args.cfg_action == "set":
            val = args.value
            if val == "-":
                val = sys.stdin.read()
            val = val.strip("\n\r")
            path = set_user_key(args.key, val)
            print(f"Wrote {args.key} to {path}", file=sys.stderr)
        elif args.cfg_action == "unset":
            path = unset_user_key(args.key)
            print(f"Removed {args.key} from {path}", file=sys.stderr)
        elif args.cfg_action == "path":
            print(user_config_path())
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1
    return 0


def resolve_credentials(provider: str) -> tuple[str, str]:
    """Return (backend, api_key). Raises ValueError if misconfigured."""
    openai_key = os.getenv("OPENAI_API_KEY")
    google_key = os.getenv("GOOGLE_API_KEY")

    if provider == "openai":
        if not openai_key:
            raise ValueError(
                "Missing OPENAI_API_KEY (--provider openai).\n\n" + _api_key_setup_hint()
            )
        return "openai", openai_key
    if provider == "gemini":
        if not google_key:
            raise ValueError(
                "Missing GOOGLE_API_KEY (--provider gemini).\n\n" + _api_key_setup_hint()
            )
        return "gemini", google_key

    if google_key:
        return "gemini", google_key
    if openai_key:
        return "openai", openai_key
    raise ValueError("No API keys found (need OPENAI_API_KEY and/or GOOGLE_API_KEY).\n\n" + _api_key_setup_hint())


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    if getattr(args, "cmd", None) == "config":
        return _dispatch_config(args)

    git_cwd: Path | None = None
    if args.repo is not None:
        try:
            git_cwd = git_repo_root(args.repo)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    try:
        load_prgen_env()
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1

    try:
        backend, api_key = resolve_credentials(args.provider)
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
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
            print(
                f"No commits or file changes vs {args.base}. Adjust --base or make changes.",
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

        return 0

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
