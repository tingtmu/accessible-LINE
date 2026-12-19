# Releasing

Releases are built and published by `.github/workflows/release.yml` when a tag `vX.Y.Z` is
pushed. It runs CI first, checks that the tag equals the version in `pyproject.toml`, builds
the sdist and wheel, then publishes to PyPI with trusted publishing (no API token).

## One-time setup (the maintainer does this)
1. Check that the name `accessible-line-mcp` is free on https://pypi.org.
2. On PyPI, add a **pending publisher** (Account settings > Publishing) with exactly:
   project `accessible-line-mcp`, owner `tingtmu`, repository `accessible-LINE`, workflow
   `release.yml`, environment `pypi`.
3. On GitHub, create the environment `pypi` (Settings > Environments), add yourself as a
   required reviewer (a publish then waits for your approval) and limit its deployment
   branches and tags to `v*`.
4. Optionally protect the tag pattern `v*` (Settings > Rules) so only maintainers can create it.
5. For the MCP registry (`research/mcp-registry.md`): download `mcp-publisher` (asset
   `mcp-publisher_windows_amd64.tar.gz` from github.com/modelcontextprotocol/registry releases).
   The server name `io.github.tingtmu/accessible-line-mcp` is proved by the GitHub login and by
   the `<!-- mcp-name: ... -->` line in README.md (the PyPI description): keep that line.

## Checklist for every release
1. All ROADMAP items planned for this version are done; `main` is green in CI.
2. Pick the version (SemVer). Edit `pyproject.toml` (`version`),
   `src/accessible_line/__init__.py` (`__version__`) and `server.json` (`version` and
   `packages[0].version`); unit tests fail if they differ. Run `mcp-publisher validate`.
3. `uv lock`, then commit `uv.lock` (the lock file records the project version).
4. In `CHANGELOG.md`, rename `Unreleased` to `[X.Y.Z] - YYYY-MM-DD` and start a new empty
   `Unreleased` section.
5. Run locally: `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .`,
   `uv run pytest`, `uv run python scripts/privacy_check.py` (needs your local
   `.tmp/private-terms.txt`; CI cannot check the private terms, so this local run is the real gate).
6. With LINE in the background, run the live smoke: `uv run python scripts/smoke.py --send`.
7. `uv build --no-sources`, then check the wheel twice: (a) install it into a clean venv and
   start its `accessible-line-mcp` entry point; (b) run
   `uvx --from dist/<wheel> accessible-line-mcp`. Both must answer an MCP `initialize`.
8. Commit ("Release X.Y.Z"), then tag and push: `git tag vX.Y.Z` and
   `git push origin main vX.Y.Z`. Do not tag before step 1-7 are green.
9. Approve the `pypi` environment when the workflow waits. Watch it finish.
10. Create the GitHub Release from the tag (copy the CHANGELOG section as notes).
11. Verify: `uvx accessible-line-mcp` in a fresh shell, and the PyPI page renders the README.
12. Publish to the MCP registry, only once PyPI serves this version (the registry reads the
    `mcp-name` line from its description): `mcp-publisher login github` (device flow; again
    when the token has expired), then `mcp-publisher publish` in the repo root. Check
    `https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.tingtmu/accessible-line-mcp`.
    A registry version is immutable and cannot be published twice: to fix its metadata,
    make the fix part of the next patch release.

## If something goes wrong
- A PyPI file cannot be replaced or re-uploaded under the same version. Fix forward: bump the
  patch version and release again. A bad release can be **yanked** on PyPI (it stays
  installable by exact pin but is no longer picked by default).
- A failed workflow before `publish` is safe: fix, delete the tag
  (`git push origin :refs/tags/vX.Y.Z`, `git tag -d vX.Y.Z`) and tag again.
- Actions are referenced by major version tag. For stricter supply-chain control, pin them
  to commit SHAs.
- Note: `uvx` may pick a newer Python than the tested 3.12 and 3.13. Pin with
  `uvx --python 3.12 accessible-line-mcp` if a dependency has no wheel yet.
