from __future__ import annotations

import getpass
import os
import re
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import typer
from click.core import ParameterSource
from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from prgen.config import (
    PersistedConfigKey,
    load_prgen_env,
    public_config_rows,
    read_cli_defaults_from_config,
    set_user_key,
    unset_user_key,
    user_config_path,
)
from prgen.defaults import ModelTier, ProviderChoice, model_for_tier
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


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"prgen {_prog_version()}")
        raise typer.Exit(0)


def _api_key_setup_hint() -> str:
    return (
        "Run: prgen config\n"
        "Keys live in ~/.config/prgen/config.json (prgen config set …, or edit that file)."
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


def resolve_credentials(provider: ProviderChoice) -> tuple[str, str]:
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
    raise ValueError("No API keys configured.\n\n" + _api_key_setup_hint())


def run_summarize(
    *,
    repo: Path | None,
    base: str,
    provider: ProviderChoice,
    tier: ModelTier,
    model: str | None,
    context: str,
) -> int:
    git_cwd: Path | None = None
    if repo is not None:
        try:
            git_cwd = git_repo_root(repo)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    try:
        load_prgen_env()
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1

    try:
        backend, api_key = resolve_credentials(provider)
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1

    if model is not None:
        model_id = model
    else:
        model_id = model_for_tier(
            "openai" if backend == "openai" else "gemini",
            tier,
        )

    try:
        try:
            verify_base_ref(base, cwd=git_cwd)
        except GitRefError as exc:
            print(f"prgen: {exc}", file=sys.stderr)
            return 1

        diff = get_diff(base, cwd=git_cwd)
        commits = get_commits(base, cwd=git_cwd)

        if not diff and not commits:
            print(
                f"No commits or file changes vs {base}. Adjust --base or make changes.",
                file=sys.stderr,
            )
            return 1

        template = load_prompt_template()
        prompt = build_prompt(
            template=template,
            diff=diff,
            commits=commits,
            additional_context=context,
        )

        with loading():
            if backend == "openai":
                output = OpenAIProvider(api_key=api_key, model=model_id).generate(prompt)
            else:
                output = GeminiProvider(api_key=api_key, model=model_id).generate(prompt)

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


app = typer.Typer(
    name="prgen",
    help=(
        "PR title and body from git diff and commits vs --base. "
        "Optional defaults for --base, --provider, and --tier: ~/.config/prgen/config.json."
    ),
    invoke_without_command=True,
    no_args_is_help=False,
)

config_app = typer.Typer(
    name="config",
    help="Configure ~/.config/prgen/config.json (interactive when no subcommand).",
    invoke_without_command=True,
    no_args_is_help=False,
)
app.add_typer(config_app, name="config")


@app.callback()
def _root(
    ctx: typer.Context,
    _version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Print version.",
    ),
    repo: Path | None = typer.Option(
        None,
        "-C",
        "--repo",
        metavar="PATH",
        help="Git working directory (git -C).",
    ),
    base: str = typer.Option(
        "origin/main",
        "--base",
        help="Merge base ref for diff and log vs HEAD.",
    ),
    provider: ProviderChoice = typer.Option(
        "auto",
        "--provider",
        help="auto picks Gemini when both API keys exist in config.",
    ),
    tier: ModelTier = typer.Option(
        "default",
        "--tier",
        help="Cheaper/faster vs stronger models.",
    ),
    model: str | None = typer.Option(
        None,
        "--model",
        metavar="ID",
        help="Overrides --tier preset.",
    ),
    context: str = typer.Option(
        "none",
        "--context",
        metavar="TEXT",
        help="Extra text merged into the prompt.",
    ),
) -> None:
    if ctx.invoked_subcommand is not None:
        return
    cfg_base, cfg_provider, cfg_tier = read_cli_defaults_from_config()
    if ctx.get_parameter_source("base") == ParameterSource.DEFAULT and cfg_base is not None:
        base = cfg_base
    if ctx.get_parameter_source("provider") == ParameterSource.DEFAULT and cfg_provider is not None:
        provider = cfg_provider
    if ctx.get_parameter_source("tier") == ParameterSource.DEFAULT and cfg_tier is not None:
        tier = cfg_tier
    raise typer.Exit(
        run_summarize(
            repo=repo,
            base=base,
            provider=provider,
            tier=tier,
            model=model,
            context=context,
        )
    )


@config_app.callback()
def _config_entry(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is not None:
        return
    raise typer.Exit(run_interactive_config())


@config_app.command("set", help="Set KEY to VALUE in config JSON.")
def _config_set(
    key: PersistedConfigKey = typer.Argument(help="Field name."),
    value: str = typer.Argument(help="Value; use - for stdin"),
) -> None:
    try:
        val = value
        if val == "-":
            val = sys.stdin.read()
        val = val.strip("\n\r")
        path = set_user_key(key, val)
        print(f"Wrote {key} to {path}", file=sys.stderr)
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        raise typer.Exit(1) from exc


@config_app.command("unset", help="Remove KEY from config JSON.")
def _config_unset(
    key: PersistedConfigKey = typer.Argument(help="Field name."),
) -> None:
    try:
        path = unset_user_key(key)
        print(f"Removed {key} from {path}", file=sys.stderr)
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        raise typer.Exit(1) from exc


@config_app.command(
    "show",
    help="Print config.json (non-secret values; API keys as set or unset only).",
)
def _config_show() -> None:
    try:
        rows = public_config_rows()
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        raise typer.Exit(1) from exc
    console = Console()
    path = user_config_path()
    console.print(f"[dim]{path}[/dim]\n")
    table = Table(box=box.SIMPLE, show_header=True, padding=(0, 1))
    table.add_column("Key", style="bold")
    table.add_column("Value")
    for key, val, is_secret in rows:
        if is_secret:
            value_cell = (
                Text("set", style="green bold")
                if val == "set"
                else Text("unset", style="yellow")
            )
        elif val == "unset":
            value_cell = Text("unset", style="dim")
        else:
            value_cell = Text(val, style="cyan")
        table.add_row(key, value_cell)
    console.print(table)


@config_app.command("path", help="Print config file path.")
def _config_path() -> None:
    typer.echo(user_config_path())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
