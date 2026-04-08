# prgen

Generate a pull request title and description from `git diff` and commit history.

## Setup

Put API keys in the environment or a `.env` file (loaded from the current directory, and from the repo given with `-C` when you use it):

- `OPENAI_API_KEY` — OpenAI
- `GEMINI_API_KEY` or `GOOGLE_API_KEY` — Gemini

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
- If there is **no diff and no commits** vs the base, prgen asks whether to continue when stdin is a TTY; otherwise pass **`--allow-empty`** (e.g. in CI).
- **`--copy-title`** / **`--copy-body`** (macOS) copy only that field to the clipboard—run the command twice if you need both.
