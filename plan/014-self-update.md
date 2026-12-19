# plan/014 — Update accessible-LINE from the tray and settings window

## Context
Today the user upgrades by hand (README "Upgrading": quit the tray, restart agents), and
with `uvx` they may not even know a new version exists. User decisions (2026-12-18):
- **One-click update**: the tray menu and the settings window show "Update to X.Y.Z"; a
  click upgrades in the background, restarts the tray and tells the user to restart their
  agents (running MCP servers keep the old code; we never stop them).
- **Check at tray start, at most once a day, with an opt-out** (default on). Only one
  HTTPS GET to PyPI leaves the machine: no config, chat or machine data.

Research: `research/self-update.md`. Adversarial review (Opus) of the first draft: two
critical findings (tool-mode upgrade under locked `.pyd` files; uv found or configured
through an agent-influenced PATH/env) and six major ones, all folded in below.

## Install modes
| Mode | Detect | Update |
|---|---|---|
| uvx | a `archive-v0` path segment in `sys.prefix`, no `uv-receipt.toml` | **automatic**: builds a new env dir next to the old one, so nothing in use is touched |
| uv tool | `<sys.prefix>\uv-receipt.toml` exists, requirement unpinned (read with `tomllib`) | **guided** unless step 1 proves an in-place upgrade safe: "close your agents and quit the tray, then run `uv tool upgrade accessible-line-mcp`" (copy button) |
| pinned uv tool | receipt pins a version | guided: show the `uv tool install accessible-line-mcp==X` command |
| dev (editable) | `direct_url.json` `dir_info.editable` | guided: "git pull, then uv sync" |
| other / uv not found | anything else | guided: `pip install -U accessible-line-mcp` or the uv command |

Why tool mode is not automatic: `uv tool upgrade` rewrites the env that the tray and every
running server have loaded; a dependency bump (Pillow, pydantic-core: most releases) hits
locked `.pyd` files on Windows and can leave a half-replaced env that neither the tray nor
any agent can start. A guided step the user runs with everything closed cannot.

## Design (one new module)
`gui/updater.py`, pure logic, unit-tested with fakes (no Tk, no `uiautomation`):
- `install_mode() -> Mode` (`uvx | tool | tool_pinned | dev | other`), stdlib only.
- `find_uv() -> Path | None`, hardened like `launch.py`'s threat model (the agent's cwd and
  env are not trusted): only an absolute `uv.exe` (never `.cmd`/`.bat`) that exists, from
  `UV_INSTALL_DIR`, `XDG_BIN_HOME`, `~\.local\bin`, then PATH entries that are absolute and
  not the cwd or under it. `$UV` is ignored. The dialog shows the uv path it will run.
- uv always runs with `cwd=config_dir`, `CREATE_NO_WINDOW`, no shell, fixed argv, and an
  **allowlisted env** (`SYSTEMROOT`, `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `TEMP`,
  `TMP`, `PATH` reduced as above, proxy vars): inherited `UV_INDEX_URL`, `UV_CONFIG_FILE`,
  `UV_TOOL_DIR`, ... never reach it. Never killed on timeout: waited on in a thread.
- `latest() -> str | None`: `GET https://pypi.org/pypi/accessible-line-mcp/json`, 5 s
  timeout, `User-Agent: accessible-line-mcp/<ver>`; boundary validation with a pydantic
  model (`info.version`, `info.yanked`); `info.version` must `re.fullmatch(r"\d+(\.\d+){1,3}")`
  before it is compared or put into argv; yanked → not offered; any error → `None`, logged
  by exception type only. No ETag, no `requires_python` check (uv refuses incompatible
  versions and the verify step catches it).
- `newer(latest, current)` via `shortcut.version_key` on validated strings only.
- uvx update (`build_uvx_env(uv, X) -> Built | None`):
  1. `uv --no-config tool run --refresh-package accessible-line-mcp --from
     accessible-line-mcp==X python -I -c <print sys.prefix and the installed version>`
     (live-verified: `python` is the tool env's own interpreter; no new CLI flag needed).
  2. Validate the printed prefix: under an `archive-v0` dir, `pythonw.exe` exists, the
     env's `importlib.metadata` version (read via that python) is >= X.
- Respawn (uvx): `launch.spawn_tray(config_dir, exe=<prefix>\pythonw.exe)` (generalized
  from today's `sys.executable`), so `-I` and `--background` stay and `_sync_shortcuts`
  retargets the shortcut to the new env. The old tray then **waits up to 30 s for the new
  version's tray mutex** (`OpenMutexW` on `single_instance.mutex_name` for version X) and
  only then quits through the normal path (scheduler stop, which lets a send finish). No
  mutex in time → stay, and show the manual command.
- One update in flight per tray (flag); menu and window share it.
- State outside `config.json`: `update.json` **next to `config.json`** (since plan/022 in the
  state root; `%APPDATA%` turned out to be virtualized per packaged app too): `check: bool = true`, `last_check`, `latest`. Atomic write;
  corrupt → defaults. Not reachable through MCP. Not in `config.json` because `Settings` is
  `extra="forbid"`.
- No check at all when `ACCESSIBLE_LINE_CONFIG` is set (test/smoke/CI trays), same rule as
  shortcuts.

UI:
- Tray: at start, if `check` and `last_check` older than 24 h, check on a background
  thread (never the Tk thread), result through the existing command queue. One menu item,
  only when a newer version is known: "Update to X.Y.Z…". It opens a dialog: version, the
  uv path (uvx) or the command to run (guided modes, copy button), and "your agents keep the
  old version until you restart them". uvx: "Update" → "Updating…" → toast with the outcome.
- Settings window: under the version, "X.Y.Z available — Update…" (same dialog) and a
  checkbox "Check for updates". EN + zh-TW in `gui/strings.py`.
- Never: auto-install, polling after start, `uv cache clean`, killing agent processes,
  `uv self update`, downloading uv.

## Mixed versions (new rule, also for future plans)
After an update, older servers keep running until agents restart, against the same
`config.json`. Rule: a release must not make the tray write a `config.json` an older server
rejects. New `Settings` fields must be read-tolerant one release before the tray writes them
(or the tray omits fields at their defaults). Test: an N-1 `Settings` schema loads a config
written by N with defaults. README notes that a pinned client command
(`uvx accessible-line-mcp@2.2.0`) never moves.

## Steps
1. **Live verification** in a scratch `UV_TOOL_DIR`/`UV_CACHE_DIR`/`UV_TOOL_BIN_DIR` under
   `.tmp/`, published 2.2.0 → 2.3.0, never the user's env or uv cache:
   (a) the uvx refresh command builds the new env and a later plain `uvx` uses it;
   (b) spawning `<prefix>\pythonw.exe -I -m accessible_line.gui.tray --background` from that
   env works detached; (c) tool mode with the tray and a server running: `uv tool upgrade`
   outcome and env integrity (decides whether tool mode stays guided: default yes).
   Record in `research/self-update.md`.
2. `spawn_tray(..., exe=...)`; `updater.py` + unit tests (modes on
   fake prefixes/receipts, uv discovery rejects cwd/.cmd/$UV, env allowlist, version regex,
   yanked/timeout/garbage, outcome mapping from fake subprocess results, mutex wait timeout,
   `update.json` round trip and corruption, no check with `ACCESSIBLE_LINE_CONFIG`).
3. Tray item + dialog + toast; settings-window line + checkbox; strings.
4. Mixed-versions test and the rule in `AGENTS.md`/`GLOSSARY.md` if it names a new term;
   README "Upgrading"; CHANGELOG.
5. Verifier (Sonnet): ruff, pytest, privacy check; live in the scratch env: a 2.2.0-era
   uvx tray (built from this branch with the version faked) finds the newer version,
   updates, the new tray appears, the old one quits, the shortcut retargets; the user's own
   tray untouched.
6. Adversarial review of the diff (Opus), fix confirmed findings, commit.

## Diff review (Opus) — fixed
- `find_uv` trusted PATH and `Path.home()` (agent-influenced env; the tray's cwd is the config
  folder, so the cwd filter protected nothing): now only `<profile>\.local\bin\uv.exe`,
  the profile from `SHGetKnownFolderPath`; uv's PATH is System32 only.
- The new env could land in another cache than the user's uvx: uv now gets `--cache-dir` =
  the cache this tray runs from, and the probe must come back from that cache.
- The probe reads `accessible_line.__version__` (what the mutex uses), not dist metadata.
- After 120 s without the new tray: a toast, and the old tray keeps waiting and quits once
  the new one runs (no false "nothing changed").
- `latest` is set on the Tk thread only; `check()` re-reads `update.json` before saving so an
  untick during the fetch survives; a second Update click while a dialog is open is ignored;
  uv's stderr tail goes to tray.log; the restarted tray reopens the window (unfocused).
- Kept as is: plain uvx re-resolves (live-verified), so "restart your agents" is right for
  unpinned uvx; pinned uvx is documented, not detected. The guided command is selectable
  text, not a copy button.
