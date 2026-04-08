# prgen

Generate a pull request title and description from `git diff` and commit history.

## Setup

Set API keys via your **shell environment** or **`~/.config/prgen/config.json`** (see below). Variables:

- `OPENAI_API_KEY` — OpenAI
- `GOOGLE_API_KEY` — Google AI Studio / Gemini

**prgen does not read `.env` in the project you pass with `-C` or in the current directory**, so API keys meant for that application are not picked up for PR generation. Use **`prgen config`** or export variables in your shell.

Exported variables still take precedence over values in **`config.json`**. To use another config directory, set **`XDG_CONFIG_HOME`** (file is `$XDG_CONFIG_HOME/prgen/config.json`).

A one-time migration copies **`~/.config/prgen/.env`** into **`config.json`** if the JSON file does not exist yet, then deletes **`.env`**.

### Set keys from the CLI

Writes go to **`~/.config/prgen/config.json`** (see `prgen config path`). Allowed names: **`OPENAI_API_KEY`**, **`GOOGLE_API_KEY`**.

```bash
prgen config                    # interactive prompts (hidden input)
prgen config set OPENAI_API_KEY sk-...
prgen config set GOOGLE_API_KEY - < key.txt    # value read from stdin
prgen config unset OPENAI_API_KEY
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

- **`--base`** defaults to `origin/main`. That ref must exist (run `git fetch origin`) or use a local branch name such as `--base main`.
- If there is **no diff and no commits** vs the base, prgen exits with an error.
