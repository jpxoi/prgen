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

## PyPI Trusted Publishing (one-time)

So GitHub Actions can upload **without** a `PYPI_TOKEN` secret:

1. [Add a trusted publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/) for project **`prgen-cli`**, repository **`jpxoi/prgen`**, workflow **`publish.yml`**.

## Publish (PyPI + GitHub Release)

CI (**lint, typecheck, build**) runs on pushes and pull requests to **`main`**.

Pushing a tag **`v*`** runs [`.github/workflows/publish.yml`](https://github.com/jpxoi/prgen/actions/workflows/publish.yml): build, upload to PyPI, create a GitHub Release. The tag must match **`project.version`** in `pyproject.toml` (e.g. version `0.2.2` → tag **`v0.2.2`**).

### PR-first flow (recommended)

If **`main`** only moves via merged PRs, land the version bump on **`main`** through a PR, then tag.

1. **Branch** from `main`, run **`uv version …`** (above), then commit and push the branch:

   ```bash
   git checkout -b release/v0.2.2
   uv version 0.2.2
   git add pyproject.toml uv.lock
   git commit -m "chore: release v0.2.2"
   git push -u origin release/v0.2.2
   ```

2. Open a **PR**, wait for **CI** to pass, **merge** to **`main`**.

3. **Update local `main`** and create the tag on the commit that already contains the new version (usually **`HEAD`** after pull):

   ```bash
   git checkout main
   git pull origin main
   git tag -a v0.2.2 -m "Release v0.2.2"
   git push origin v0.2.2
   ```

   Use the real version: **`v`** + same string as **`project.version`**. Pushing a tag you never created locally produces: `src refspec … does not match any`.

4. The **Publish** workflow runs on that tag push.

**Tagging from GitHub (optional):** After the PR is merged, use **Releases → Draft a new release** → create new tag **`v0.2.2`** on the **default** branch. That still matches `on: push: tags: ["v*"]`. Pick the commit that includes the bumped **`pyproject.toml`**.

### Direct on `main` (solo / emergency)

1. On **`main`**, bump with **`uv version`**, commit, push:

   ```bash
   git add pyproject.toml uv.lock
   git commit -m "chore: release v0.2.2"
   git push origin main
   ```

2. Tag and push:

   ```bash
   git tag -a v0.2.2 -m "v0.2.2"
   git push origin v0.2.2
   ```

If the workflow reports a version mismatch, the tag name (without **`v`**) must equal **`project.version`** in **`pyproject.toml`**.

## Manual publish (optional)

From a clean tree:

```bash
rm -rf dist/
uv build
uv publish
```

Use a PyPI API token if not using Trusted Publishing.
