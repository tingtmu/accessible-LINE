# 023: Reinforce privacy_check.py

Status: implemented 2026-12-19; plan and diff reviewed.

## Context
`scripts/privacy_check.py` only matches terms from the gitignored `.tmp/private-terms.txt`.
That file did not exist on the dev PC and never exists in CI, so the check passed with
"0 terms": a real chat name, email or home path would not be caught (ROADMAP item).
Goal: fail loudly locally when there are no terms, and add generic privacy patterns for the
current tree. Moderate scope: no pre-commit framework, no history regex scan.

## Decision: no gitleaks
The repo is public with GitHub secret scanning and push protection enabled: provider
secrets are already caught across history and at push time. gitleaks in CI would duplicate
that, add a sha256 pin to bump by hand, and (via `workflow_call` in `release.yml`) let a false
positive block a release. Research kept in `research/gitleaks.md` should this change.

## Changes

### 1. `scripts/privacy_check.py`
- **Terms are required locally**: exit 1 when `.tmp/private-terms.txt` is missing or has no
  non-comment term, with a message on how to create it. No bypass flag. The only exemption
  is GitHub Actions (`GITHUB_ACTIONS == "true"`, not `CI`, which dev tools may set): a
  notice, and the pattern rules still run.
- **Private terms** (unchanged scope: current files + history) are never exempted by the
  marker or `ALLOWED_PATHS`. History is read with `git log -p --all --format=%B` (no
  author/committer lines, so an identity term does not always hit) and decoded with
  `errors="replace"`.
- **Pattern rules** (current files: `git ls-files --cached --others --exclude-standard`):
  - `email`: allow `noreply`, `*.noreply.github.com`, `example.com/org/net`, `*.example`,
    `*.invalid`, `*.test`, `localhost`.
  - `user_path`: `C:\Users\<name>` / `C:/Users/<name>` (also `\\`-escaped); allow
    placeholders (`<...>`, `{...}`, `%...%`, `$env:...`, `Public`, `Default`, `USERNAME`, plus `user`, `name`, `someone`, `example`); Git Bash
    `/c/Users/<name>` is matched too, and the name stops at `)]>|`.
  - `phone`: TW mobile `09xx-xxx-xxx`, `09xxxxxxxx`, `+886 9xx xxx xxx`, boundaries
    `(?<![0-9A-Za-z])` / `(?![0-9A-Za-z])` (no hits in hashes or hex).
  - token kinds from `accessible_line.redact.RULES`, filtered by an explicit set:
    `private_key, aws_key, github_token, slack_token, google_api_key, api_key, jwt`
    (not `password`/`code`/`card_number`/`tw_national_id`: noisy on docs). Matched on the
    whole file text (private_key spans lines); offsets mapped to line numbers.
- **Exemptions (pattern rules only)**: a line containing `privacy-check: allow` is skipped;
  `ALLOWED_PATHS = ("tests/test_redact.py", "plan/016-redaction.md")` skips deliberate
  synthetic data. Skip `uv.lock` and non-UTF-8/binary files.
- **Output never shows matched text**: `path:line kind` only (terms stay "#N").
- Pure-function shaped (`scan_text(path, text) -> list[Finding]`), stdlib +
  `accessible_line.redact`; docstring says to run via `uv run`. Well under 300 lines.

### 2. `tests/test_privacy_check.py`
Load the script with `importlib.util.spec_from_file_location`. Synthetic values are built by
string concatenation so this file needs no exemption. Cases: each rule hits; allowlisted
emails/placeholders pass; hex/hash strings do not hit `phone`; marker skips a pattern hit
but not a term; `ALLOWED_PATHS` does not exempt terms; matched text never in output;
missing/empty terms → fail locally, notice under `GITHUB_ACTIONS=true`, `CI=1` alone still
fails.

### 3. Docs
`AGENTS.md` commands line, `docs/RELEASING.md` (release step), `CHANGELOG.md` (Unreleased),
`ROADMAP.md` (remove the item).

### 4. Local terms file (outside git)
The user (or Claude from its memory, on request) creates `.tmp/private-terms.txt` with the
test group, bot and real group names; gitignored.

## Verification
- `uv run pytest` green; ruff, format, pyright clean.
- Without terms file → exit 1; empty file → exit 1; `GITHUB_ACTIONS=true` → notice + 0
  (pattern rules still run); `CI=1` alone → 1.
- A synthetic email / `C:\Users\someone` / phone / token in an untracked scratch file →
  fails with `path:line kind`, matched text not printed; removing it → OK.
- With a terms file present → OK on the current tree and history.
