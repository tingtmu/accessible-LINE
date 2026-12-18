# Self-update from the tray (research)

Goal: one-click "Update" in the tray: check PyPI (at tray start, at most daily, opt-out), upgrade
in the background, restart the tray, tell the user to restart their agents.
Legend: **[doc]** stated in a primary source; **[src]** read in uv's source (main, Dec 2026);
**[live]** observed read-only on this machine (uv 0.13.15); **[inferred]** my reasoning, verify.
Nothing here was upgraded, uninstalled or cache-cleaned.

## 1. Detecting the install mode

Facts:
- Cache default on Windows `%LOCALAPPDATA%\uv\cache`; override `UV_CACHE_DIR`, `--cache-dir`
  [doc: https://docs.astral.sh/uv/reference/storage/ , https://docs.astral.sh/uv/concepts/cache/].
  `uv cache dir` printed `...\AppData\Local\uv\cache` [live].
- Tool envs live in the uv tools dir (`UV_TOOL_DIR`) [doc: https://docs.astral.sh/uv/reference/environment/].
  `uv tool dir` printed `...\AppData\Roaming\uv\tools` [live] (the storage page implies
  `...\uv\data\tools`; trust the command, not the page). Each tool has `<tools>\<name>\` with
  `uv-receipt.toml` and `Scripts\` [live]; executables are copied to `~/.local/bin` on Windows
  [doc: https://docs.astral.sh/uv/concepts/tools/].
- uvx ephemeral envs: `uvx` envs are "stored in the uv cache directory and ... disposable"
  [doc: https://docs.astral.sh/uv/concepts/tools/]. Layout [live]: `cache\environments-v2\<hash>\<interp-hash>`
  is a 27-byte pointer file; the real venv is under `cache\archive-v0\<id>\`. So a uvx env's
  `sys.prefix` is `...\uv\cache\archive-v0\<id>`.
- Editable dev install: PEP 610 `direct_url.json` with `"dir_info": {"editable": true}`
  [doc: https://peps.python.org/pep-0610/]; [live] this repo's `.venv` has exactly
  `{"url":"file:///C:/.../accessible-LINE","dir_info":{"editable":true}}`.

Recommended check order (all pure stdlib, `Path.resolve()` + case-insensitive compare):
1. `direct_url.json` via `importlib.metadata.distribution("accessible-line-mcp").read_text("direct_url.json")`
   has `dir_info.editable == true` (or `url` starts with `file:`) -> **dev**. No self-update; show "update with git pull / uv sync".
2. `sys.prefix` is under the cache dir (`UV_CACHE_DIR` if set, else `%LOCALAPPDATA%\uv\cache`),
   path part `archive-v0` -> **uvx**. (Getting the cache dir without uv on PATH: env var, else the default.
   If `uv` is found, `uv cache dir` is authoritative.)
3. `sys.prefix` parent is the tools dir (`UV_TOOL_DIR`, else `uv tool dir`, else
   `%APPDATA%\uv\tools`) **and** `<sys.prefix>\uv-receipt.toml` exists -> **uv tool**.
   The receipt check is the robust part and works even if the dir env var differs between processes.
4. Otherwise (`INSTALLER` file says `pip`, any other venv) -> **pip/other**: show the command
   `pip install -U accessible-line-mcp`, do not run it.
`INSTALLER` (`uv` vs `pip`) alone is not enough: uv writes `uv` for all three uv modes [inferred; observed `uv` for the dev venv].

Finding `uv.exe` from a pythonw process (PATH may be empty):
- uv sets `UV` = "the path to the binary that was used to invoke uv", propagated to all subprocesses
  [doc: https://docs.astral.sh/uv/reference/environment/]. In uvx mode the server is a uv child, and the
  tray inherits the env (launch.py uses Popen's default env) [inferred] -> use `os.environ["UV"]` first.
  In uv-tool mode the client runs the `~/.local/bin` exe directly, so `UV` is unset.
- Standalone installer puts uv in the executable dir: `%XDG_BIN_HOME%`, else `%XDG_DATA_HOME%\..\bin`,
  else `%USERPROFILE%\.local\bin`; override `UV_INSTALL_DIR` [doc: https://docs.astral.sh/uv/reference/storage/].
  [live] `C:\Users\<me>\.local\bin\uv.exe`.
- Fallback chain: `$UV` -> `shutil.which("uv")` -> `UV_INSTALL_DIR\uv.exe` -> `XDG_BIN_HOME` ->
  `~\.local\bin\uv.exe` -> (pip/winget/scoop installs are on PATH so `which` covers them). If none: show
  the manual command, never download uv. For tool mode also remember `<tools>\<name>\uv-receipt.toml`
  is uv's own record, so the tray could only run uv if it exists.

## 2. uvx mode

- Docs say after the first run "`uvx` will use the cached version of the tool unless a different version
  is requested", and `@latest` "refresh[es] the cache" [doc: https://docs.astral.sh/uv/concepts/tools/].
- Source tells a more nuanced story [src: `crates/uv-tool-commands/src/run.rs`,
  `crates/uv-environment-operations/src/environment.rs`]: plain `uvx pkg` (a) reuses a `uv tool install`ed env if it
  satisfies the request; else (b) calls `CachedEnvironment::from_spec`, which **resolves first** and keys the
  env by a hash of the *resolved distributions* (+ interpreter), then looks it up in `environments-v2`.
  `pkg@latest` adds `Refresh::All` and a `==latest` constraint, and skips step (a).
  Consequences [inferred from source]:
  - A new release gets a **new env dir** (new resolution hash). The old env (possibly locked by a running
    server) is never modified, so there is no file-lock problem in uvx mode.
  - A plain `uvx pkg` picks the new version as soon as its resolution sees it, i.e. once the cached
    simple-index entry is revalidated (PyPI sends `cache-control: max-age=900` on the JSON API [live];
    uv respects HTTP caching headers [doc: https://docs.astral.sh/uv/concepts/cache/]). So the "stale forever" case
    is mostly about that window and about `--offline`. Needs live verification (open question 1).
- Command that pre-builds the new env without starting the server (the console script
  `accessible-line-inspect` is argparse-based, `--help` exits, no stdio server):
  `uv tool run --refresh-package accessible-line-mcp --from accessible-line-mcp accessible-line-inspect --help`
  (`--refresh-package`: "force uv to revalidate cached data for a specific dependency"
  [doc: https://docs.astral.sh/uv/concepts/cache/]; `--from` is how uvx names the package [doc: tools page]).
  Alternative `uvx accessible-line-mcp@latest`-style: `uv tool run --from accessible-line-mcp@latest accessible-line-inspect --help`
  [`@latest` doc'd for the main target; its use with `--from` is `ToolRequest::parse(target, from)` in run.rs, unverified].
  A plain later `uvx accessible-line-mcp` then resolves the same (freshly cached) index data -> same hash -> same env [inferred].
- Do not use `uv cache clean accessible-line-mcp`: the docs only say it clears that package's entries
  [doc: cache page], but it would delete env/archive files a running old server uses (Windows lock) and is
  more destructive than needed. Not needed given the new-env-dir behaviour.
- Tray restart path: the new env's python is under a new `archive-v0\<id>`. Get it from the helper's own
  output, not guessing: run the same uv command with `python -c "import sys;print(sys.prefix)"`? That needs the env's
  python as the executable: `uv tool run --refresh-package accessible-line-mcp --from accessible-line-mcp python -c "..."`
  (`python` is an env executable; verify, open question 2). Simpler: spawn the new tray *through uv*:
  `uv tool run --from accessible-line-mcp pythonw -I -m accessible_line.gui.tray` (open question 2).

## 3. `uv tool install` mode on Windows

- `uv tool upgrade` updates the **existing env in place** (not recreated), then `remove_entrypoints`, then
  `finalize_tool_install` [src: `crates/uv-tool-commands/src/upgrade.rs` L540-575]. Docs: "Tool upgrades will
  reinstall the tool executables, even if they have not changed" [doc: tools page].
- Entry-point handling [src: `crates/uv-tool-commands/src/common.rs`]:
  - removal failure is only `warn!` (not fatal);
  - install does `fs_err::copy(src, target)` from `<env>\Scripts\x.exe` to `~/.local/bin\x.exe`; **the only
    special case** is when the target is the running uv itself (`self_replace`, Windows-only). There is no rename-aside /
    trampoline swap for other running exes.
  So with the server running as `~\.local\bin\accessible-line-mcp.exe` (what an MCP client launches by name),
  Windows refuses to overwrite it (os error 5/32) -> `uv tool upgrade` exits non-zero at the very last step
  [inferred from src + the known Windows behaviour in https://github.com/astral-sh/uv/issues/11134 , open, `needs-decision`,
  maintainers: "probably worth doing this for executables"; no fix as of the page].
  The env itself is already upgraded at that point (package files are `.py`, not locked) [inferred],
  but the receipt is not rewritten and uv reports failure.
- The bin-dir `.exe` is a trampoline that embeds the entry-point script and the venv python path
  [inferred; uv-trampoline design]; if so, a stale `.exe` still runs the *new* package code after upgrade
  (open question 3). `Scripts\accessible-line-mcp.exe` inside the env is not locked when clients start the bin copy.
- Also locked while running: the env's `pythonw.exe`/`python.exe` and any loaded `.pyd` (Pillow, comtypes). Our package is
  pure Python, so only a dependency bump touching those would hit this.
- Safest sequence in tool mode [inferred]:
  1. Tray runs `uv tool upgrade accessible-line-mcp` as a detached child (no console, `CREATE_NO_WINDOW`), captures stderr.
  2. Success -> read the new version via `uv tool list` or the env's `importlib.metadata`; restart tray; "restart your agents".
  3. Non-zero exit but `uv tool list`/metadata shows the new version -> treat as "updated, stale launcher .exe";
     tell the user to restart agents (and, if the new version is not what the exe runs, to close agents then
     click "Retry").
  4. Still old version (e.g. locked `.pyd`) -> message "close all agents that use accessible-LINE, then retry"; no auto-kill.
  Do not kill the user's MCP servers; do not `uv tool uninstall` (loses config of entrypoints and fails on locked files too).
  Pinned installs (`uv tool install accessible-line-mcp==X`) are not upgraded; uv prints a hint [src: upgrade.rs L253]:
  detect via the receipt (`requirements` has a specifier) and show the command instead.

## 4. PyPI version check

- Endpoint: `GET https://pypi.org/pypi/accessible-line-mcp/json` [doc: https://docs.pypi.org/api/json/]. Verified [live]:
  200, `content-type: application/json`, `cache-control: max-age=900, public`, `etag` present (use `If-None-Match`
  to make daily checks cheap/304), `info.version` = `2.3.0`, `info.yanked` = false, `info.requires_python` = `>=3.12`,
  keys `releases` (keyed by version; docs say new code should prefer the index API for file info).
- Yanked: `info.yanked` is for the latest release's files; per-file `yanked` is in `releases[v][*]` and in the Simple
  JSON API (`yanked` optional bool/str per file) [doc: https://peps.python.org/pep-0691/]. PyPI's `info.version` is
  the latest non-prerelease, non-yanked [inferred; verify]. Check `info.yanked is False` and `info.requires_python`
  vs the running Python (`>=3.12`; ours is the same, but compare in case a future release raises it).
- Rate limits: the JSON docs page has no caching/rate-limit guidance [doc: fetched page]. Evidence is the
  `max-age=900` header [live]. Once a day with a timeout (~5 s), a descriptive generic `User-Agent`
  (`accessible-line-mcp/<ver>`; no machine data) and failures swallowed silently is well within any reasonable limit [inferred].
- Version compare: `packaging` is **not** a runtime dependency (pyproject.toml has none; in uv.lock it is only pulled by
  `pytest`, dev group). Use the existing `shortcut.version_key` (tuple of ints, `()` on unparsable) or move it to a small
  `versions.py`; it ignores pre-releases (`2.4.0rc1` -> `()` sorts lowest, which is the safe direction since `info.version`
  is stable). Only offer an update when `version_key(latest) > version_key(__version__)`.
- Privacy: the request reveals IP and UA only; no config/chat data. The opt-out lives in a separate
  `update.json`, NOT config.json (`Settings` is `extra="forbid"`: a new key breaks older running servers; plan/014).
  The check must run on a worker thread, never the Tk thread.

## 5. Restarting the tray

- `single_instance`: mutex `Local\accessible-line-tray-<__version__>-<hash of config path>` [src: gui/single_instance.py].
  Because `__version__` is in the name, the **new** version's tray gets a different mutex, so it can start while the old one
  is still alive; the old one must be told to exit (and the helper should wait for the old tray's mutex to disappear or
  its PID to exit, to avoid two tray icons). Same-version restart (reinstall) would collide with the old tray, so exit first.
- Spawn plan: old tray (a) starts the upgrade, (b) on success launches a detached helper/new tray using the **new** interpreter,
  (c) exits. Use `launch.spawn_tray`-style flags (DETACHED_PROCESS | NEW_PROCESS_GROUP, breakaway retry) but with an explicit
  interpreter path, since `tray_argv()` uses `sys.executable` (the old env) [src: gui/launch.py].
  - tool mode: same path (`<tools>\accessible-line-mcp\Scripts\pythonw.exe`) -> new code after upgrade; `sys.executable` is still right.
  - uvx mode: new env path unknown to the old tray; spawn through uv (`uv tool run --from accessible-line-mcp pythonw -I -m ...`, open
    question 2) or resolve it by running the env's python once and reading `sys.prefix`.
  - Old tray's own `pythonw.exe` and Python modules are in an env that stays on disk in both modes, so exiting after spawn is safe.
- Shortcuts: `shortcut.sync` retargets only when a newer tray runs (version_key + target existence)
  [src: gui/shortcut.py]; in uvx mode the new tray will retarget the `.lnk` to the new archive path, as intended.
- Agents' MCP servers keep running the old code in memory until restarted; the tray must say so after success
  (and cannot restart them: not our process tree).

## Recommended mechanism per install mode

| Mode | Detect | Update action |
|---|---|---|
| uvx | `sys.prefix` in `<cache>\archive-v0\` | `uv tool run --refresh-package accessible-line-mcp --from accessible-line-mcp accessible-line-inspect --help` (creates the new env, no server); new tray via uv; no file locks (new env dir) |
| uv tool | `sys.prefix` in tools dir + `uv-receipt.toml` | `uv tool upgrade accessible-line-mcp`; verify version afterwards; tolerate launcher-exe copy failure; ask to close agents on real failure |
| editable dev | `direct_url.json` editable | Show "git pull && uv sync", no automatic action |
| pip/other | none of the above | Show `pip install -U accessible-line-mcp`, no automatic action |

## Open questions to verify live (a scratch dir, never the user's env)

1. uvx: after publishing a new version, does plain `uvx accessible-line-mcp` (a) pick it after <=15 min with no refresh,
   (b) after the refresh command above immediately? Check `uvx -v` output ("Resolved ... " / env hash).
2. Does `uv tool run --from <pkg> pythonw ...` / `python -c` work for an env interpreter (python is not a package entry
   point), and does `--from accessible-line-mcp@latest` parse? If not, run `accessible-line-inspect` with a flag that prints `sys.prefix`
   (small code addition) to learn the env path.
3. Tool mode: with the bin-dir `accessible-line-mcp.exe` running, exact outcome of `uv tool upgrade` (error text, exit code,
   is the env upgraded, does the stale trampoline run new code)? Use a throwaway `UV_TOOL_DIR`/`UV_TOOL_BIN_DIR`
   with a published older version.
4. Does `info.version` ever return a yanked/pre-release version (yank the latest in a test project on TestPyPI)?
5. Does `uv tool upgrade` honour `UV_OFFLINE`/proxy settings the tray inherits? Behaviour when uv itself is outdated
   (`uv self update` is out of scope; never run it).

## Live results (2026-12-18, uv 0.13.15, scratch `UV_CACHE_DIR`/`UV_TOOL_DIR` under `.tmp/`)
- `uv tool run --from accessible-line-mcp==2.2.0 python -c "..."` works: `python` resolves to
  the tool env's own interpreter (`<prefix>\Scripts\python.exe`); `Scripts\pythonw.exe` exists.
  So no new CLI flag is needed to learn the new env's prefix and version (open question 2).
- `uv tool run --refresh-package accessible-line-mcp --from accessible-line-mcp==2.3.0 python -c ...`
  built a **new** `archive-v0\<id>` (2.3.0); the 2.2.0 env stayed untouched.
- Right after, a plain `uv tool run --from accessible-line-mcp ...` (what `uvx` does) used the same
  2.3.0 env (open question 1, (b)).
- Not tested: tool mode under locked `.pyd` files. Tool mode stays guided (plan/014), so it
  is not needed.
- Side finding: `accessible-line-inspect --help` crashes with `UnicodeEncodeError` when stdout
  is a cp1252 pipe (the help text has CJK). Do not use it as a probe.
- Plain `uvx` re-resolves (review question, 2026-12-18): in a fresh scratch cache, a run with
  `--exclude-newer` built an old-version env; the next plain `uv tool run --from
  accessible-line-mcp` built and used a new 2.3.0 env instead of reusing the old one. So
  restarting agents is enough for unpinned uvx (within PyPI's 15-minute index cache).
