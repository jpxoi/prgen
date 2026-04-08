# Releasing

## Version bump

Use **`uv`** to change `project.version` in `pyproject.toml` (do not edit the version line by hand unless you prefer).

Show the current version:

```bash
uv version
```

Bump by SemVer rule:

```bash
uv version --bump patch    # 0.2.1 → 0.2.2
uv version --bump minor    # 0.2.1 → 0.3.0
uv version --bump major    # 0.2.1 → 1.0.0
```

Or set an exact version:

```bash
uv version 0.2.2
```

`uv` updates the lockfile as needed. Commit **`pyproject.toml`** and **`uv.lock`** together.

## Publish (PyPI + GitHub Release)

CI (**lint, typecheck, build**) runs on pushes and pull requests to **`main`**.

Pushing a tag **`v*`** runs `.github/workflows/publish.yml`: build, upload to PyPI, create a GitHub Release. The tag must match **`project.version`** in `pyproject.toml` (e.g. version `0.2.2` → tag `v0.2.2`).

1. On **`main`**, bump the version with `uv version` (above), then commit and push:

   ```bash
   git add pyproject.toml uv.lock
   git commit -m "chore: release v0.2.2"
   git push origin main
   ```

2. Create the tag **locally** (it must exist before you push it), then push the tag:

   ```bash
   git tag -a v0.2.2 -m "v0.2.2"
   git push origin v0.2.2
   ```

   Use the same version as in `pyproject.toml`. Pushing a tag you never created produces: `src refspec … does not match any`.

## PyPI Trusted Publishing (one-time)

So GitHub Actions can upload **without** a `PYPI_TOKEN` secret:

1. [Add a trusted publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/) for project **`prgen-cli`**, repository **`jpxoi/prgen`**, workflow **`publish.yml`**.

## Manual publish (optional)

From a clean tree:

```bash
rm -rf dist/
uv build
uv publish
```

Use a PyPI API token if not using Trusted Publishing.
