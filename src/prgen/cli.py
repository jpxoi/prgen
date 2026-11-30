from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Annotated, cast

import typer
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from prgen.about import AUTHOR, REPO_URL, package_version
from prgen.api_errors import format_provider_error
from prgen.config import (
    PersistedConfigKey,
    load_prgen_env,
    public_config_rows,
    read_cli_defaults_from_config,
    read_persisted_config,
    set_user_key,
    unset_user_key,
    user_config_path,
)
from prgen.defaults import (
    BACKENDS,
    DEFAULT_EFFORT,
    DEFAULT_LANG,
    DEFAULT_MODELS,
    EFFORT_CHOICES,
    LANG_CHOICES,
    MODEL_CONFIG_KEYS,
    PROVIDER_CHOICES,
    Backend,
    Effort,
    Lang,
    ProviderChoice,
    default_models_help,
    gemini_supports_effort,
    openai_supports_effort,
)
from prgen.gh_utils import (
    GhError,
    PrOptions,
    PrTarget,
    create_pr,
    find_open_pr,
    prepare_pr,
    push_branch,
    update_pr,
)
from prgen.git_utils import (
    GitNotFoundError,
    GitRefError,
    ensure_git_available,
    find_pr_template,
    get_commits,
    get_diff,
    get_omitted_files,
    git_repo_root,
    verify_base_ref,
)
from prgen.http_debug import HttpDebugLog, print_http_debug
from prgen.prompting import build_prompt, load_prompt_template
from prgen.ui import loading, print_pr_summary


def _option_from_default(ctx: typer.Context, name: str) -> bool:
    """True when the user did not pass the option (Click/Typer default).

    Avoid importing ``click``: recent Typer vendors Click and may not install it.
    """
    source = ctx.get_parameter_source(name)
    return source is None or getattr(source, "name", "") == "DEFAULT"


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"prgen {package_version()}")
        typer.echo(f"Author: {AUTHOR}")
        typer.echo(REPO_URL)
        raise typer.Exit(0)


def _api_key_setup_hint() -> str:
    return (
        "Run: prgen config\n"
        "Keys live in ~/.config/prgen/config.json (prgen config set …, or edit that file).\n"
        "Or install and log in to the `claude` or `codex` CLI to use your subscription."
    )


def extract_tag(text: str, tag: str) -> str | None:
    match = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else None


def _print_config_table(console: Console) -> None:
    rows = public_config_rows()
    path = user_config_path()
    console.print(f"[dim]{path}[/dim]\n")
    table = Table(box=box.SIMPLE, show_header=True, padding=(0, 1))
    table.add_column("Key", style="bold")
    table.add_column("Value")
    for key, val, is_secret in rows:
        if is_secret:
            value_cell = (
                Text("set", style="green bold") if val == "set" else Text("unset", style="yellow")
            )
        elif val == "unset":
            value_cell = Text("unset", style="dim")
        else:
            value_cell = Text(val, style="cyan")
        table.add_row(key, value_cell)
    console.print(table)


def run_interactive_config() -> int:
    """Interactive wizard for ~/.config/prgen/config.json (all persisted keys)."""
    if not sys.stdin.isatty():
        print(
            "prgen: `config` needs an interactive terminal (stdin is not a TTY).",
            file=sys.stderr,
        )
        return 1

    console = Console(stderr=True)
    try:
        data = read_persisted_config()
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1

    console.print(
        Panel.fit(
            "[bold]Interactive config[/bold]\n"
            f"[dim]prgen v{package_version()} · {AUTHOR}[/dim]\n\n"
            "[dim]• API keys: hidden; empty = leave unchanged.\n"
            "• [bold]OLLAMA_HOST[/bold]: optional; shown when set (not secret).\n"
            "• Any field: type [bold]-[/bold] to remove the saved value.\n"
            "• Defaults: Enter accepts the suggested default.\n"
            "• Omit saving implicit defaults (auto / default) unless you change them.[/dim]",
            title="prgen",
            border_style="dim",
        )
    )
    console.print()

    updates: dict[str, str] = {}
    unsets: list[str] = []

    console.print("[bold]API keys[/bold]\n")
    for key, label in (
        ("OPENAI_API_KEY", "OpenAI"),
        ("GOOGLE_API_KEY", "Google AI / Gemini"),
    ):
        hint = " [dim](saved)[/dim]" if (data.get(key) or "").strip() else ""
        try:
            line = Prompt.ask(
                f"{label}{hint}",
                password=True,
            )
        except (EOFError, KeyboardInterrupt):
            console.print("\n[yellow]Aborted.[/yellow]")
            return 1
        line = (line or "").strip()
        if line == "-":
            if (data.get(key) or "").strip():
                unsets.append(key)
        elif line:
            updates[key] = line

    console.print("\n[bold]Ollama[/bold]\n")
    cur_ollama_host = (data.get("OLLAMA_HOST") or "").strip()
    hint_oh = " [dim](saved)[/dim]" if cur_ollama_host else ""
    console.print(
        "[dim]OLLAMA_HOST is the HTTP URL for `ollama serve` (e.g. "
        "http://127.0.0.1:11434). Empty = leave unchanged.[/dim]"
    )
    try:
        raw_oh = Prompt.ask(
            f"OLLAMA_HOST{hint_oh}",
            console=console,
            default=cur_ollama_host,
        )
    except (EOFError, KeyboardInterrupt):
        console.print("\n[yellow]Aborted.[/yellow]")
        return 1
    raw_oh = (raw_oh or "").strip()
    if raw_oh == "-":
        if cur_ollama_host:
            unsets.append("OLLAMA_HOST")
    elif raw_oh != cur_ollama_host:
        if raw_oh:
            updates["OLLAMA_HOST"] = raw_oh

    console.print("\n[bold]CLI defaults[/bold]\n")

    cur_base = (data.get("base") or "").strip()
    try:
        raw_base = Prompt.ask(
            "Merge base ref (git)",
            default=cur_base,
        ).strip()
    except (EOFError, KeyboardInterrupt):
        console.print("\n[yellow]Aborted.[/yellow]")
        return 1
    if raw_base == "-":
        if cur_base:
            unsets.append("base")
    elif raw_base != cur_base:
        if raw_base:
            updates["base"] = raw_base

    cur_p = (data.get("provider") or "").strip()
    if cur_p not in PROVIDER_CHOICES:
        cur_p = ""
    prompt_p = cur_p if cur_p else "auto"
    provider_choices = list(PROVIDER_CHOICES)
    if cur_p:
        provider_choices = [*provider_choices, "-"]
    console.print(
        "[dim]Provider: auto picks from API keys, then the claude / codex CLIs; "
        "ollama is local and needs `--model`; claude / codex use your CLI login.[/dim]"
    )
    try:
        raw_p = Prompt.ask(
            "Provider",
            console=console,
            choices=provider_choices,
            default=prompt_p,
        )
    except (EOFError, KeyboardInterrupt):
        console.print("\n[yellow]Aborted.[/yellow]")
        return 1
    raw_p = raw_p.strip()
    if raw_p == "-":
        if cur_p:
            unsets.append("provider")
    elif raw_p == cur_p or (not cur_p and raw_p == "auto"):
        pass
    else:
        updates["provider"] = raw_p

    cur_e = (data.get("effort") or "").strip()
    if cur_e not in EFFORT_CHOICES:
        cur_e = ""
    effort_choices = list(EFFORT_CHOICES)
    if cur_e:
        effort_choices = [*effort_choices, "-"]
    console.print(
        "[dim]Reasoning effort: sent only to models that support it "
        f"(default {DEFAULT_EFFORT}).[/dim]"
    )
    try:
        raw_e = Prompt.ask(
            "Reasoning effort",
            console=console,
            choices=effort_choices,
            default=cur_e or DEFAULT_EFFORT,
        ).strip()
    except (EOFError, KeyboardInterrupt):
        console.print("\n[yellow]Aborted.[/yellow]")
        return 1
    if raw_e == "-":
        if cur_e:
            unsets.append("effort")
    elif raw_e != cur_e and not (not cur_e and raw_e == DEFAULT_EFFORT):
        updates["effort"] = raw_e

    cur_l = (data.get("lang") or "").strip()
    if cur_l not in LANG_CHOICES:
        cur_l = ""
    lang_choices = list(LANG_CHOICES)
    if cur_l:
        lang_choices = [*lang_choices, "-"]
    console.print("[dim]Language of the PR title and description.[/dim]")
    try:
        raw_l = Prompt.ask(
            "Language",
            console=console,
            choices=lang_choices,
            default=cur_l or DEFAULT_LANG,
        ).strip()
    except (EOFError, KeyboardInterrupt):
        console.print("\n[yellow]Aborted.[/yellow]")
        return 1
    if raw_l == "-":
        if cur_l:
            unsets.append("lang")
    elif raw_l != cur_l and not (not cur_l and raw_l == DEFAULT_LANG):
        updates["lang"] = raw_l

    chosen = updates.get("provider", "" if "provider" in unsets else cur_p)
    if chosen in BACKENDS:
        backend = cast(Backend, chosen)
        key = MODEL_CONFIG_KEYS[backend]
        cur_m = (data.get(key) or "").strip()
        builtin = DEFAULT_MODELS[backend]
        if builtin:
            console.print(f"[dim]Model for {backend}: empty = built-in default ({builtin}).[/dim]")
        elif backend == "codex":
            console.print("[dim]Model for codex: empty = model from ~/.codex/config.toml.[/dim]")
        else:
            console.print("[dim]Model for ollama: required (e.g. llama3.1:8b).[/dim]")
        try:
            raw_m = Prompt.ask(f"Model ({key})", console=console, default=cur_m).strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[yellow]Aborted.[/yellow]")
            return 1
        if raw_m == "-":
            if cur_m:
                unsets.append(key)
        elif raw_m and raw_m != cur_m:
            updates[key] = raw_m
    else:
        console.print(
            "[dim]Per-provider models: prgen config set <provider>_model <id> "
            "(e.g. claude_model sonnet).[/dim]"
        )

    if not unsets and not updates:
        console.print("\n[dim]No changes.[/dim]")
        return 0

    try:
        for key in dict.fromkeys(unsets):
            unset_user_key(key)
        for key, value in updates.items():
            set_user_key(key, value)
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1

    console.print("\n[green]Saved.[/green]\n")
    _print_config_table(console)
    return 0


def resolve_credentials(provider: ProviderChoice) -> tuple[Backend, str]:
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
    if provider == "ollama":
        return "ollama", ""
    if provider in ("claude", "codex"):
        from prgen.providers.cli_agent_provider import cli_available

        if not cli_available(provider):
            raise ValueError(
                f"`{provider}` CLI not found on PATH (--provider {provider}). "
                "Install it and log in first."
            )
        return cast(Backend, provider), ""

    if google_key:
        return "gemini", google_key
    if openai_key:
        return "openai", openai_key

    from prgen.providers.cli_agent_provider import cli_available

    for cli in ("claude", "codex"):
        if cli_available(cli):
            return cast(Backend, cli), ""
    raise ValueError(
        "No API keys configured and no `claude` / `codex` CLI found.\n\n" + _api_key_setup_hint()
    )


def _effort_label(backend: str, model_id: str | None, effort: Effort) -> str:
    """Effort actually sent, or n/a when the backend/model has no such setting."""
    if backend in ("claude", "codex"):
        return effort
    if backend == "openai" and model_id and openai_supports_effort(model_id):
        return effort
    if backend == "gemini" and model_id and gemini_supports_effort(model_id):
        return effort
    return "n/a"


def _open_pr(target: PrTarget, title: str, body: str, opts: PrOptions, *, cwd: Path | None) -> int:
    """Confirm, push if asked, then create or update the PR with gh."""
    console = Console(stderr=True, highlight=False)
    existing = target.existing
    if existing is not None:
        question = (
            f"Update PR #{existing.number} ({existing.title}) with this title and description?"
        )
        if opts.draft:
            console.print("[dim]--draft is ignored: the PR already exists.[/dim]")
    else:
        kind = "draft PR" if opts.draft else "PR"
        where = "in the browser" if opts.web else "on GitHub"
        question = f"Open {kind} {target.head} → {target.base} {where}?"
    if target.needs_push:
        question = f"Push {target.head} to {target.remote} first. {question}"

    if not opts.yes:
        try:
            ok = Confirm.ask(question, console=console, default=True)
        except (EOFError, KeyboardInterrupt):
            ok = False
        if not ok:
            console.print("[yellow]No PR changes made.[/yellow]")
            return 0

    try:
        if target.needs_push:
            push_branch(target, cwd=cwd)
            if existing is None:
                # A PR may have appeared since the checks (e.g. opened from another run).
                existing = find_open_pr(target.head, cwd)
                if existing is not None and not opts.yes:
                    try:
                        ok = Confirm.ask(
                            f"PR #{existing.number} already exists for {target.head}. "
                            "Update its title and description instead?",
                            console=console,
                            default=True,
                        )
                    except (EOFError, KeyboardInterrupt):
                        ok = False
                    if not ok:
                        console.print(f"[yellow]No PR changes made.[/yellow] {existing.url}")
                        return 0
        if existing is not None:
            url = update_pr(existing, title, body, opts, cwd=cwd)
            console.print(f"[green]Updated PR #{existing.number}[/green]")
        else:
            url = create_pr(target, title, body, opts, cwd=cwd)
            if not opts.web:
                console.print("[green]Created PR[/green]")
    except GhError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1
    if url:
        print(url)
    return 0


def run_summarize(
    *,
    repo: Path | None,
    base: str,
    provider: ProviderChoice,
    effort: Effort,
    lang: Lang,
    model: str | None,
    config_models: dict[Backend, str],
    context: str,
    ollama_pull_if_missing: bool,
    verbose: bool,
    pr: PrOptions | None = None,
) -> int:
    try:
        ensure_git_available()
    except GitNotFoundError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1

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

    model_id = (model or "").strip() or config_models.get(backend) or DEFAULT_MODELS[backend] or ""
    if backend == "ollama" and not model_id:
        print(
            "prgen: --provider ollama needs a model: pass --model (for example llama3.1:8b) "
            "or run `prgen config set ollama_model <name>`.",
            file=sys.stderr,
        )
        return 1

    try:
        try:
            verify_base_ref(base, cwd=git_cwd)
        except GitRefError as exc:
            print(f"prgen: {exc}", file=sys.stderr)
            return 1

        diff = get_diff(base, cwd=git_cwd)
        commits = get_commits(base, cwd=git_cwd)
        omitted = get_omitted_files(base, cwd=git_cwd)
        pr_template = find_pr_template(cwd=git_cwd)

        if not diff and not commits and not omitted:
            print(
                f"No commits or file changes vs {base}. Adjust --base or make changes.",
                file=sys.stderr,
            )
            return 1

        pr_target: PrTarget | None = None
        if pr is not None:
            if not pr.yes and not sys.stdin.isatty():
                print(
                    "prgen: --pr asks for confirmation; run it in a terminal or pass --yes.",
                    file=sys.stderr,
                )
                return 1
            try:
                pr_target = prepare_pr(base, pr, cwd=git_cwd)
            except GhError as exc:
                print(f"prgen: {exc}", file=sys.stderr)
                return 1

        template = load_prompt_template()
        prompt = build_prompt(
            template=template,
            diff=diff,
            commits=commits,
            additional_context=context,
            omitted_files=omitted,
            pr_template=pr_template,
            lang=lang,
        )

        debug = HttpDebugLog() if verbose else None
        if verbose:
            commit_count = commits.count("<commit-message")
            print(
                f"prgen: provider={backend} model={model_id or 'default'} "
                f"effort={_effort_label(backend, model_id, effort)} lang={lang}",
                file=sys.stderr,
            )
            print(
                f"prgen: git base={base} commits={commit_count} "
                f"diff_chars={len(diff)} prompt_chars={len(prompt)}",
                file=sys.stderr,
            )
            if omitted:
                print(f"prgen: lockfiles left out of diff: {', '.join(omitted)}", file=sys.stderr)
            if pr_template is not None:
                print(f"prgen: using PR template {pr_template[0]}", file=sys.stderr)

        try:
            if backend in ("claude", "codex"):
                from prgen.providers.cli_agent_provider import (
                    ClaudeCliProvider,
                    CodexCliProvider,
                )

                cli_cls = ClaudeCliProvider if backend == "claude" else CodexCliProvider
                with loading(model=model_id or f"{backend} (default model)"):
                    output = cli_cls(model=model_id or None, effort=effort, debug=debug).generate(
                        prompt
                    )
            elif backend == "ollama":
                from prgen.providers.ollama_provider import OllamaProvider

                output = OllamaProvider(
                    model=model_id,
                    pull_if_missing=ollama_pull_if_missing,
                    debug=debug,
                ).generate(prompt)
            else:
                with loading(model=model_id):
                    if backend == "openai":
                        from prgen.providers.openai_provider import OpenAIProvider

                        output = OpenAIProvider(
                            api_key=api_key,
                            model=model_id,
                            effort=effort,
                            debug=debug,
                        ).generate(prompt)
                    else:
                        from prgen.providers.gemini_provider import GeminiProvider

                        output = GeminiProvider(
                            api_key=api_key,
                            model=model_id,
                            effort=effort,
                            debug=debug,
                        ).generate(prompt)
        except ImportError as exc:
            print(f"prgen: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:
            print(
                "prgen: " + format_provider_error(exc, backend=backend, verbose=verbose),
                file=sys.stderr,
            )
            if debug is not None:
                debug.add_exception(exc)
                print_http_debug(debug)
            return 1

        if debug is not None:
            print_http_debug(debug)

        summary = extract_tag(output, "summary")
        body = extract_tag(output, "body")

        has_parts = bool(summary and body)
        print_pr_summary(
            summary if has_parts else None,
            body if has_parts else None,
            output,
        )

        if pr is not None and pr_target is not None:
            if not (summary and body):
                print(
                    "prgen: the model output has no <summary>/<body> tags; not opening a PR.",
                    file=sys.stderr,
                )
                return 1
            return _open_pr(pr_target, summary, body, pr, cwd=git_cwd)

        return 0

    except Exception as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        return 1


_CREDIT_EPILOG = f"[dim]{AUTHOR} · {REPO_URL}[/dim]"

app = typer.Typer(
    name="prgen",
    help=(
        "PR title and body from git diff and commits vs --base. "
        "Optional defaults (base, provider, effort, lang, context, <provider>_model): "
        "~/.config/prgen/config.json."
    ),
    invoke_without_command=True,
    no_args_is_help=False,
    epilog=_CREDIT_EPILOG,
)

config_app = typer.Typer(
    name="config",
    help="Configure ~/.config/prgen/config.json (interactive when no subcommand).",
    invoke_without_command=True,
    no_args_is_help=False,
    epilog=_CREDIT_EPILOG,
)
app.add_typer(config_app, name="config")


@app.callback()
def _root(
    ctx: typer.Context,
    _version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Print version.",
        ),
    ] = False,
    repo: Annotated[
        Path | None,
        typer.Option(
            "-C",
            "--repo",
            metavar="PATH",
            help="Git working directory (git -C).",
        ),
    ] = None,
    base: Annotated[
        str,
        typer.Option(
            "--base",
            help="Merge base ref for diff and log vs HEAD.",
        ),
    ] = "origin/main",
    provider: Annotated[
        ProviderChoice,
        typer.Option(
            "--provider",
            help=(
                "auto: Gemini, then OpenAI (API keys), then the claude / codex CLIs. "
                "claude / codex use your CLI login (subscription). ollama needs a model."
            ),
        ),
    ] = "auto",
    effort: Annotated[
        Effort,
        typer.Option(
            "--effort",
            help="Reasoning effort; sent only to models that support it.",
        ),
    ] = DEFAULT_EFFORT,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            metavar="ID",
            help=(f"Overrides <provider>_model in config. Defaults: {default_models_help()}."),
        ),
    ] = None,
    context: Annotated[
        str,
        typer.Option(
            "--context",
            metavar="TEXT",
            help="Extra context for the model (motivation, focus, tone). Config: context.",
        ),
    ] = "",
    lang: Annotated[
        Lang,
        typer.Option(
            "--lang",
            help="Language of the PR title and description.",
        ),
    ] = DEFAULT_LANG,
    ollama_pull: Annotated[
        bool,
        typer.Option(
            "--pull",
            help="With --provider ollama, download the model if missing locally.",
        ),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            "-v",
            help=(
                "Print provider, model, effort, token usage, and HTTP headers "
                "(API providers only) to stderr."
            ),
        ),
    ] = False,
    pr: Annotated[
        bool,
        typer.Option(
            "--pr",
            help="Create the GitHub PR with gh (or update the open one for this branch).",
            rich_help_panel="Pull request (gh)",
        ),
    ] = False,
    push: Annotated[
        bool,
        typer.Option(
            "--push",
            help="With --pr, push the branch if it isn't on the remote or has new commits.",
            rich_help_panel="Pull request (gh)",
        ),
    ] = False,
    draft: Annotated[
        bool,
        typer.Option(
            "--draft",
            help="With --pr, open the PR as a draft.",
            rich_help_panel="Pull request (gh)",
        ),
    ] = False,
    reviewer: Annotated[
        list[str] | None,
        typer.Option(
            "--reviewer",
            metavar="LOGIN",
            help="With --pr, request a review (repeatable or comma-separated).",
            rich_help_panel="Pull request (gh)",
        ),
    ] = None,
    assignee: Annotated[
        list[str] | None,
        typer.Option(
            "--assignee",
            metavar="LOGIN",
            help="With --pr, assign someone; `me` assigns you (repeatable).",
            rich_help_panel="Pull request (gh)",
        ),
    ] = None,
    web: Annotated[
        bool,
        typer.Option(
            "--web",
            help="With --pr, open GitHub's PR form in the browser, prefilled.",
            rich_help_panel="Pull request (gh)",
        ),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            "-y",
            help="With --pr, skip the confirmation prompt.",
            rich_help_panel="Pull request (gh)",
        ),
    ] = False,
) -> None:
    if ctx.invoked_subcommand is not None:
        return
    pr_only = {
        "--push": push,
        "--draft": draft,
        "--reviewer": bool(reviewer),
        "--assignee": bool(assignee),
        "--web": web,
        "--yes": yes,
    }
    used = [flag for flag, on in pr_only.items() if on]
    if used and not pr:
        print(f"prgen: {', '.join(used)} only work together with --pr.", file=sys.stderr)
        raise typer.Exit(1)
    pr_options = (
        PrOptions(
            push=push,
            draft=draft,
            web=web,
            yes=yes,
            reviewers=reviewer or [],
            assignees=assignee or [],
        )
        if pr
        else None
    )
    try:
        cfg = read_cli_defaults_from_config()
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        raise typer.Exit(1) from exc
    if _option_from_default(ctx, "base") and cfg.base is not None:
        base = cfg.base
    if _option_from_default(ctx, "provider") and cfg.provider is not None:
        provider = cfg.provider
    if _option_from_default(ctx, "effort") and cfg.effort is not None:
        effort = cfg.effort
    if _option_from_default(ctx, "lang") and cfg.lang is not None:
        lang = cfg.lang
    if _option_from_default(ctx, "context") and cfg.context is not None:
        context = cfg.context
    raise typer.Exit(
        run_summarize(
            repo=repo,
            base=base,
            provider=provider,
            effort=effort,
            lang=lang,
            model=model,
            config_models=cfg.models,
            context=context,
            ollama_pull_if_missing=ollama_pull,
            verbose=verbose,
            pr=pr_options,
        )
    )


@config_app.callback()
def _config_entry(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is not None:
        return
    raise typer.Exit(run_interactive_config())


@config_app.command("set", help="Set KEY to VALUE in config JSON.")
def _config_set(
    key: Annotated[PersistedConfigKey, typer.Argument(help="Field name.")],
    value: Annotated[str, typer.Argument(help="Value; use - for stdin")],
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
    key: Annotated[PersistedConfigKey, typer.Argument(help="Field name.")],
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
        _print_config_table(Console())
    except ValueError as exc:
        print(f"prgen: {exc}", file=sys.stderr)
        raise typer.Exit(1) from exc


@config_app.command("path", help="Print config file path.")
def _config_path() -> None:
    typer.echo(user_config_path())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
