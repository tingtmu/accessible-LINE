# gitleaks (research for privacy_check / CI)

**Decision (plan/023): not adopted.** GitHub secret scanning and push protection are on for
this public repo and cover provider secrets across history and at push time.

Researched 2026-12-19 from primary sources:
- README: https://github.com/gitleaks/gitleaks/blob/master/README.md
- Releases: https://github.com/gitleaks/gitleaks/releases (via `gh release view/download`)
- Default config: https://github.com/gitleaks/gitleaks/blob/master/config/gitleaks.toml
- Action README: https://github.com/gitleaks/gitleaks-action

## 1. Version and assets

Latest stable: **v8.30.1** (published 2026-03-21, not draft, not prerelease).
Checksums file: `gitleaks_8.30.1_checksums.txt` (release asset; sha256, one per line).

| Platform | Asset | sha256 |
|---|---|---|
| linux x64 | `gitleaks_8.30.1_linux_x64.tar.gz` | `551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb` |
| windows x64 | `gitleaks_8.30.1_windows_x64.zip` | `d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e` |

Download URL pattern:
`https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/<asset>`
Note the asset naming: `x64` (not `amd64`), version without the `v` inside the file name.

Pin-and-verify in CI (no third-party action, no license key):
```
curl -sSfL -o gl.tgz https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz
echo "551f6fc8...470eb  gl.tgz" | sha256sum -c -
tar -xzf gl.tgz gitleaks
```

## 2. CLI for scanning full git history

Current commands (`gitleaks --help`): `completion`, `dir`, `git`, `help`, `stdin`, `version`.
- `gitleaks git [flags] [repo-path]`: scans a git repo; runs `git log -p` under the hood.
- `gitleaks dir`: scans files/directories (no history).
- `detect` and `protect` are **deprecated since v8.19.0**, still work, hidden from `--help`. Use `git`.

Recommended history scan:
```
gitleaks git --redact --no-banner -v --config .gitleaks.toml .
```
Flags (from README help text):
- `--redact[=N]`: redact secrets in logs/stdout (default 100%; `--redact=20` shows part).
  Note: `--redact` is a bare-value flag, write `--redact` or `--redact=50`, not `--redact 50`.
- `--no-banner`: suppress banner.
- `-v, --verbose`: print each finding.
- `-c, --config <path>`: config file.
- `--log-opts "<git log opts>"`: e.g. `--log-opts="--all commitA..commitB"` to limit the range.
- `--exit-code <int>`: exit code when leaks found (default **1**).
- `-i, --gitleaks-ignore-path <path>`: .gitleaksignore file or folder (default `.`).
- `-b, --baseline-path`, `-r --report-path`, `-f --report-format` (json, csv, junit, sarif, template).
- `--ignore-gitleaks-allow`: disables inline `gitleaks:allow` comments (so inline allow is on by default).

Exit codes: `0` no leaks; `1` leaks or error encountered; `126` unknown flag.
(Because 1 means both leaks and errors, set `--exit-code` only if you need to tell them apart.)

Default config discovery (precedence):
1. `--config` / `-c`
2. env `GITLEAKS_CONFIG` (file path)
3. env `GITLEAKS_CONFIG_TOML` (file content)
4. `<target path>/.gitleaks.toml`
If none, the built-in default config is used.
`.gitleaksignore`: looked up at the repo root / current dir (`--gitleaks-ignore-path`, default `.`).
Run from the repo root and `.gitleaks.toml` + `.gitleaksignore` are both found with no flags.

## 3. Config schema

Extend the built-in rules and add a path allowlist (v8.25.0+ syntax):
```toml
title = "accessible-LINE gitleaks config"

[extend]
useDefault = true          # cannot be combined with `path = ...`

[[allowlists]]             # global; v8.25.0 replaced [allowlist] with [[allowlists]]
description = "synthetic test fixtures"
paths = [
  '''tests/fixtures/.*''',      # Go regex, matched against the file path
  '''tests/test_redact\.py''',
]
```
Details from the README:
- `[allowlist]` (single table) was replaced by `[[allowlists]]` in **v8.25.0**; rule-level
  `[rules.allowlist]` became `[[rules.allowlists]]` in v8.21.0. The shipped default config
  still contains a `# TODO: change to [[allowlists]]` and uses `[allowlist]`, so the old form
  still parses; use the new form for new files.
- Allowlist fields: `description`, `paths` (Go regexes on path), `commits`, `regexes`,
  `stopwords`, `regexTarget` ("secret" default, "match", "line"), `condition` ("OR" default,
  "AND"), `targetRules` (v8.25.0+, restrict a shared allowlist to named rule ids).
- Global allowlists take precedence over rule-specific ones. Allowlist arrays from extended
  configs are appended. Extended rules override same-id default rules. Extend depth max 2.
- Path regexes are unanchored Go regexes: anchor with `^...$` to avoid over-matching.
- Custom rule shape (not needed for default-only use): `[[rules]]` with `id`, `description`,
  `regex`, optional `path`, `keywords`, `entropy`.
- Default config header: `minVersion = "v8.25.0"`; it already allowlists `.git`, lockfiles,
  `node_modules`, venvs, images, etc.

`.gitleaksignore` (one fingerprint per line, `#` comments allowed):
```
<commit-sha>:<file-path>:<rule-id>:<start-line>
cd5226711335c68be1e720b318b7bc3135a30eb2:cmd/generate/config/rules/sidekiq.go:sidekiq-secret:23
```
- Fingerprint appears in each finding (`Fingerprint:` line in verbose output, `Fingerprint`
  field in reports; since v8.10.0). For `dir` scans (no commit) it is `<file>:<rule-id>:<line>`.
- README marks the feature "experimental and subject to change".
- Per-line alternative: add a `gitleaks:allow` comment on the offending line (on by default).
- History caveat: a fingerprint pins a specific commit, so findings in old commits stay
  suppressed only by fingerprint or by a path/regex allowlist.

## 4. fetch-depth in GitHub Actions

`actions/checkout` defaults to `fetch-depth: 1` (single commit), which defeats a history scan:
`gitleaks git` would only see the tip commit. The official gitleaks-action README example uses:
```yaml
- uses: actions/checkout@v6
  with:
    fetch-depth: 0
- uses: gitleaks/gitleaks-action@v2
```
So **yes, `fetch-depth: 0` is required** for full-history scans (on PRs it is needed for
the commit range to resolve as well). Also keep `persist-credentials: false` where possible.

Action vs binary: `gitleaks/gitleaks-action` is free for personal accounts but requires a
`GITLEAKS_LICENSE` secret for organization repos (per its README), so the pinned binary
download above avoids that dependency; the CLI itself is MIT and needs no license.
(Action licensing is from memory of the action README; re-check before relying on the action.)

## Open points for the design
- gitleaks scans git history/content only. It cannot read the local `.tmp/private-terms.txt`
  term list; it complements, not replaces, `privacy_check.py`.
- Windows local run: use the windows_x64 zip above, verify sha256, then `gitleaks git ...`.
