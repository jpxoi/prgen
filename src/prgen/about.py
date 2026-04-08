"""Project attribution (shown in CLI and Rich output)."""

from importlib.metadata import PackageNotFoundError, version

AUTHOR = "Jean Paul Fernandez"
REPO_URL = "https://github.com/jpxoi/prgen"

# PyPI distribution name (import package remains `prgen`).
_DISTRIBUTION_NAME = "prgen-cli"


def package_version() -> str:
    try:
        return version(_DISTRIBUTION_NAME)
    except PackageNotFoundError:
        return "0.0.0"
