"""Project attribution (shown in CLI and Rich output)."""

from importlib.metadata import PackageNotFoundError, version

AUTHOR = "Jean Paul Fernandez"
REPO_URL = "https://github.com/jpxoi/prgen"


def package_version() -> str:
    try:
        return version("prgen")
    except PackageNotFoundError:
        return "0.0.0"
