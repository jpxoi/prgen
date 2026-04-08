# prgen

Generate a pull request title and description from `git diff` and commit history.

**Author:** Jean Paul Fernandez · [github.com/jpxoi/prgen](https://github.com/jpxoi/prgen)

Licensed under the [MIT License](LICENSE) (copyright notice must be preserved in copies).

## Requirements

- **Python** 3.10+
- **`git`** on your `PATH` (install Git and ensure `git` works in a terminal)

## Install

From [PyPI](https://pypi.org/project/prgen/) (after you publish):

```bash
pip install prgen
# or
uv tool install prgen
```

From a clone (installs all dependencies):

```bash
uv sync
```

Formatting / lint (see `[tool.ruff]` in `pyproject.toml`):

```bash
uv run ruff format .
uv run ruff check .
```

### Publish (maintainers)

```bash
uv build
uv publish
```

## Setup

Store settings in **`~/.config/prgen/config.json`** using **`prgen config`** (interactive prompts, or `prgen config set …`). Supported fields:

- `OPENAI_API_KEY` — OpenAI
- `GOOGLE_API_KEY` — Google AI Studio / Gemini
- `base` — merge base ref (e.g. `main`, `origin/master`) when you omit **`--base`**
- `provider` — `auto`, `openai`, or `gemini` when you omit **`--provider`**
- `tier` — `default` or `pro` when you omit **`--tier`**

Explicit CLI flags always win over these defaults.

Override the config directory with **`XDG_CONFIG_HOME`** (file is `$XDG_CONFIG_HOME/prgen/config.json`).

### Set keys from the CLI

Writes go to **`~/.config/prgen/config.json`** (see `prgen config path`). Allowed keys: **`OPENAI_API_KEY`**, **`GOOGLE_API_KEY`**, **`base`**, **`provider`**, **`tier`**.

```bash
prgen config                    # wizard: API keys + base, provider, tier (Rich prompts)
prgen config set OPENAI_API_KEY sk-...
prgen config set GOOGLE_API_KEY - < key.txt    # value read from stdin
prgen config unset OPENAI_API_KEY
prgen config show                              # safe summary (keys as set/unset; colors if TTY)
prgen config path                              # print path to the file
```

## Run on another project

Use **`-C`** (same idea as `git -C`) so you can run `prgen` from anywhere:

```bash
prgen -C ~/src/my-application
```

If `prgen` is not on your `PATH`, invoke it via `uv` from the prgen repo:

```bash
uv run --directory /path/to/prgen prgen -C ~/src/my-application
```

## Install globally (optional)

From the prgen project directory:

```bash
uv tool install .
# or
pipx install .
```

Then `prgen` is available in new shells (ensure your tool install `bin` directory is on `PATH`).

## Options

See `prgen --help` for flags. Notes:

- **`--base`** defaults to `origin/main`, unless **`base`** is set in the JSON file. That ref must exist (run `git fetch origin`) or use a local branch name such as `--base main`.
- If there is **no diff and no commits** vs the base, prgen exits with an error.
