# prgen

Generate a pull request title and description from `git diff` and commit history.

![prgen CLI help](https://raw.githubusercontent.com/jpxoi/prgen/refs/heads/main/images/help.png)

**Author:** Jean Paul Fernandez · [github.com/jpxoi/prgen](https://github.com/jpxoi/prgen)

Licensed under the [GNU General Public License v3.0](LICENSE) (GPL-3.0-only).

## Requirements

- Python 3.10+
- `git` on your `PATH`
- One of:
  - OpenAI API access
  - Google Gemini API access
  - A local or remote Ollama server
  - The [Claude Code](https://claude.com/claude-code) CLI (`claude`), logged in
  - The [Codex](https://github.com/openai/codex) CLI (`codex`), logged in

## Install

From [PyPI](https://pypi.org/project/prgen-cli/):

```bash
pip install prgen-cli
# or
uv tool install prgen-cli
```

From a clone:

```bash
uv sync
```

Run the CLI with:

```bash
prgen --help
```

## What It Does

`prgen` compares `HEAD` against a base ref, collects:

- `git diff <base>...HEAD`, without dependency lockfiles (see below)
- `git log <base>..HEAD`

It sends that context to an LLM and prints:

- a PR title from `<summary>...</summary>`
- a PR description from `<body>...</body>`

If the model does not return those tags, prgen prints the raw model output instead.

### Lockfiles

Dependency lockfiles are left out of the diff: they are large, generated, and the useful
part (which dependency changed to which version) already shows up in the manifest diff
(`pyproject.toml`, `package.json`, `Cargo.toml`, …). prgen only tells the model which
lockfiles changed, by name and status (for example `uv.lock (modified)`), so it can
mention a dependency update without reading the file.

Left out, at any depth in the repo: `uv.lock`, `poetry.lock`, `pdm.lock`, `Pipfile.lock`,
`package-lock.json`, `npm-shrinkwrap.json`, `yarn.lock`, `pnpm-lock.yaml`, `bun.lock`,
`bun.lockb`, `Cargo.lock`, `go.sum`, `Gemfile.lock`, `composer.lock`, `Podfile.lock`,
`pubspec.lock`, `mix.lock`, `flake.lock`, `gradle.lockfile`.

### Pull request templates

If the repository has a default pull request template, prgen asks the model to follow
it: same headings, order, and checklists, with each section filled from the changes and
"N/A" where nothing applies. Checklist items are only checked when the changes clearly
satisfy them.

prgen looks where GitHub does, case-insensitive: `.github/`, the repo root, and `docs/`,
for `pull_request_template.md` (or `.txt`). A `PULL_REQUEST_TEMPLATE/` folder is used only
when it holds exactly one template, since GitHub has no default among several.
`--verbose` shows which template was used.

### Language

`--lang en|es|fr` (default `en`, or `lang` in the config) sets the language of the title
and description. Code identifiers, file names, commands, and the headings of a PR template
are kept as written.

```bash
prgen --lang es
prgen config set lang es
```

## Providers

`prgen` supports five backends:

- `openai`
- `gemini`
- `ollama`
- `claude` (Claude Code CLI)
- `codex` (Codex CLI)

`--provider auto` is the default.

In `auto` mode:

- Gemini is chosen when `GOOGLE_API_KEY` is available
- otherwise OpenAI is chosen when `OPENAI_API_KEY` is available
- otherwise the `claude` CLI is used if it is on your `PATH`
- otherwise the `codex` CLI is used if it is on your `PATH`
- if none of these is available, prgen exits with an error

### Claude Code and Codex CLIs

`--provider claude` and `--provider codex` run the locally installed CLI in
non-interactive mode, so the request is billed to whatever that CLI is logged in
with (for example a Claude Pro/Max or ChatGPT subscription). prgen needs no API key.

- `claude` runs `claude -p` with no tools and no saved session
- `codex` runs `codex exec` in a read-only sandbox with an ephemeral session
- both run in an empty temporary directory and receive the prompt on stdin
- `claude` defaults to `haiku`; `codex` uses the model from `~/.codex/config.toml`

If `ANTHROPIC_API_KEY` is set in your environment, Claude Code uses it instead of your subscription.

Ollama is never picked by `auto` and has no built-in default model, but both can be
configured so plain `prgen` uses it:

```bash
prgen config set provider ollama
prgen config set ollama_model llama3.1:8b
```

Or per run: `prgen --provider ollama --model llama3.1:8b`.

## Models and reasoning effort

Each provider has one default model. Override it per run with `--model`, or
persistently with `<provider>_model` in the config:

| Provider | Default model | Config key |
| --- | --- | --- |
| `openai` | `gpt-6-luna` | `openai_model` |
| `gemini` | `gemini-flash-latest` | `gemini_model` |
| `claude` | `haiku` | `claude_model` |
| `codex` | from `~/.codex/config.toml` | `codex_model` |
| `ollama` | none (required) | `ollama_model` |

Model resolution: `--model` → `<provider>_model` → built-in default.

Where a provider offers an alias that follows its current model, prgen uses it so the
default doesn't go stale: `gemini-flash-latest` (Google moves it with two weeks' notice)
and `haiku` (Claude Code). OpenAI has no such alias, so `gpt-6-luna` is pinned.

`--effort low|medium|high` (default `low`, or `effort` in the config) sets one
reasoning level for every provider. prgen sends it only when the model supports it
and leaves it out otherwise (for example `gpt-4.1`, Gemini 2.5, or Ollama).
`--verbose` shows the effort actually sent, or `n/a`.

Writing a PR summary is light work, so `low` is usually enough. Try `medium` or `high`
for large or mixed diffs.

## Quick Start

OpenAI:

```bash
prgen config set OPENAI_API_KEY sk-...
prgen
```

Gemini:

```bash
prgen config set GOOGLE_API_KEY your-key
prgen --provider gemini
```

Ollama:

```bash
prgen --provider ollama --model llama3.1:8b
```

Claude Code or Codex (uses your CLI login):

```bash
prgen --provider claude
prgen --provider claude --model sonnet --effort medium
prgen --provider codex
```

If the Ollama model is missing locally, let prgen pull it:

```bash
prgen --provider ollama --model llama3.1:8b --pull
```

## Configuration

Configuration lives in `~/.config/prgen/config.json`.

If `XDG_CONFIG_HOME` is set, prgen uses:

```bash
$XDG_CONFIG_HOME/prgen/config.json
```

You can manage the file with:

```bash
prgen config
prgen config show
prgen config path
```

Supported persisted keys:

- `OPENAI_API_KEY`
- `GOOGLE_API_KEY`
- `OLLAMA_HOST`
- `base`
- `provider`
- `effort`
- `lang`
- `context`
- `openai_model`, `gemini_model`, `ollama_model`, `claude_model`, `codex_model`

Notes:

- `OPENAI_API_KEY` and `GOOGLE_API_KEY` are treated as secrets
- `OLLAMA_HOST` is not secret and is merged into the environment if set
- `base`, `provider`, `effort`, `lang`, `context`, and the `<provider>_model` keys are
  optional CLI defaults
- the `tier` key from prgen 0.4 is ignored and dropped on the next write

Examples:

```bash
prgen config
prgen config set OPENAI_API_KEY sk-...
prgen config set GOOGLE_API_KEY your-key
prgen config set OLLAMA_HOST http://127.0.0.1:11434
prgen config set base origin/main
prgen config set provider ollama
prgen config set effort medium
prgen config set lang es
prgen config set context "Formal tone, no emojis, at most 5 bullets."
prgen config set claude_model sonnet
prgen config set ollama_model llama3.1:8b
prgen config unset OLLAMA_HOST
prgen config show
```

To read a secret value from stdin:

```bash
prgen config set OPENAI_API_KEY - < key.txt
```

## Defaults

Built-in defaults:

| Option | Default | Notes |
| --- | --- | --- |
| `--repo`, `-C` | current directory | Uses the current git repo unless you point elsewhere |
| `--base` | `origin/main` | The ref must resolve locally |
| `--provider` | `auto` | Gemini, then OpenAI (API keys), then the `claude` / `codex` CLIs |
| `--effort` | `low` | Sent only to models that support reasoning effort |
| `--model` | provider default | `gpt-6-luna` / `gemini-flash-latest` / `haiku` / Codex config; required for Ollama if `ollama_model` is unset |
| `--context` | unset | Extra context for the model (motivation, focus, tone); sent only when set |
| `--lang` | `en` | Language of the title and description: `en`, `es`, `fr` |
| `--pull` | `false` | Only relevant for Ollama |
| `--verbose`, `-v` | `false` | Print provider, model, effort, token usage, and HTTP headers to stderr |

Config-file defaults apply only when you omit the matching flag:

- `base` → `--base`
- `provider` → `--provider`
- `effort` → `--effort`
- `lang` → `--lang`
- `context` → `--context`
- `<provider>_model` → `--model`

Explicit flags always win over the config file. Default models are listed in
[Models and reasoning effort](#models-and-reasoning-effort).

## Usage

Basic usage:

```bash
prgen
```

Pick a different base:

```bash
prgen --base main
```

Run against another repository:

```bash
prgen -C ~/src/my-project
```

Override the model directly:

```bash
prgen --provider openai --model gpt-6.2-sol
prgen --provider gemini --model gemini-4-carbon --effort high
prgen --provider ollama --model mistral-small3.1
```

Add extra context:

```bash
prgen --context "Focus on customer-facing impact and rollout notes."
```

The context is added to the prompt only when you pass it (or set `context` in the
config). A `--context` flag replaces the saved one for that run.

See what prgen actually sent and used (useful on rate-limit errors):

```bash
prgen --verbose
```

With `--verbose`, prgen prints to stderr:

- provider, model, effort sent (or `n/a`), git base, commit count, and prompt size
- lockfiles left out of the diff, if any
- token usage (OpenAI / Gemini / Claude / Codex) or eval counts (Ollama)
- HTTP status and useful response headers (rate limits, request id) for OpenAI, Gemini,
  and Ollama; the `claude` and `codex` CLIs make their own requests, so no headers are shown

Transport headers are omitted. Authorization values and API keys in URLs are redacted.

## Open the Pull Request with `gh`

With `--pr`, prgen creates the pull request with the [GitHub CLI](https://cli.github.com)
using the generated title and description, or updates the open PR for the current branch.

```bash
prgen --pr                                   # create (or update) the PR, after confirming
prgen --pr --push                            # push the branch first if needed
prgen --pr --draft --reviewer ana --assignee me
prgen --pr --web                             # open GitHub's PR form in the browser, prefilled
prgen --pr --yes                             # no confirmation prompt (scripts / CI)
```

| Flag | What it does |
| --- | --- |
| `--pr` | Create the PR, or update the open one for this branch |
| `--push` | Push the branch if it isn't on the remote or has unpushed commits |
| `--draft` | Open the PR as a draft (ignored when updating) |
| `--reviewer LOGIN` | Request a review; repeatable or comma-separated |
| `--assignee LOGIN` | Assign someone; `me` assigns you; repeatable or comma-separated |
| `--web` | Open the prefilled form (or the updated PR) in the browser |
| `--yes`, `-y` | Skip the confirmation prompt |

How it works:

- the checks run **before** the model is called, so a problem doesn't waste a generation:
  `gh` installed and logged in, a branch checked out (not the base), `--base` is a branch
- prgen never pushes on its own: if the branch isn't on the remote or has unpushed
  commits, it stops and tells you to push, unless you pass `--push`
- `--base origin/main` becomes `main` for GitHub
- if the branch already has an open PR, prgen asks before replacing its title and
  description (`gh pr edit`); reviewers and assignees are added, not replaced
- the "Generated with prgen" footer is not added to the PR body
- if the model didn't return `<summary>`/`<body>`, no PR is opened
- without a terminal, `--pr` needs `--yes`
- GitHub's web form can't prefill reviewers, so `--web` and `--reviewer` can't be combined

## Behavior Notes

- prgen validates that `--base` resolves before generating anything
- if there are no commits and no file changes vs the base ref, prgen exits with an error
- when `--provider ollama --pull` is used, prgen can download the model automatically
- when stderr is a TTY, loading states and Ollama downloads use Rich UI output
- `--verbose` prints usage and, for API providers, response headers after the call (or after an error), including rate-limit metadata when the provider sends it

## Development

Install local dependencies:

```bash
uv sync
```

Format and lint:

```bash
uv run ruff format .
uv run ruff check .
```

Run from the repo without installing globally:

```bash
uv run prgen --help
```

Install the local checkout as a global tool:

```bash
uv tool install .
# or
pipx install .
```
