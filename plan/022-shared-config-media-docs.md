# 022: Shared config across agents, media in messages, README + agent setup doc (2.6.0)

Status: implemented 2026-12-19 (unreleased 2.6.0); plan and diff reviewed, live migration run.

## Context
The three "to discuss" items in ROADMAP.md, agreed with the user on 2026-12-19:
1. **Shared config**: the Claude desktop app is MSIX, so a server it starts sees `%APPDATA%`
   virtualized (`%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\accessible-line\`),
   while Codex and the settings app use the real `%APPDATA%\accessible-line\`. A chat
   allowed in one is missing in the other. Decision: **one config for all agents** (no
   per-agent profiles). Where it lives is **decided by research first** (below).
2. **Photos/videos**: `read_messages` returns only text placeholders. Decision: a **masked
   UIA probe** on the test group, then add a content-free `media` field if UIA safely
   supports it; otherwise document the limit.
3. **Docs**: Install / Connect near the top of both READMEs, a new English
   `docs/AGENT-SETUP.md`, and one line the user can paste to their agent.
One plan, one review cycle, one 2.6.0 release. Order: config research → config fix → media
probe → docs (written last, so they include the final path and media behaviour).
Also fix plan/014's stale assumption ("`%APPDATA%` not virtualized"), which affects `update.json`.

## Step 1: research (done: `research/msix-appdata.md`)
Option **B**. The Claude app keeps its children inside its virtualization (both `AppData\Roaming`
and `AppData\Local`), new files there always go to the private copy (so `atomic_write`
would recreate it), and `GetCurrentPackageFullName` returns NO_PACKAGE even in a virtualized
process. All state therefore moves to `%USERPROFILE%\.accessible-line\`, which every
process sees the same way.

## Step 2: one shared state root (adversarial review of 2026-12-19 applied)
- New `paths.py`: `root()` = `FOLDERID_Profile` (from Windows, reuse `updater._profile`; not
  the agent-influenced `USERPROFILE`/`APPDATA` env) `/ .accessible-line`; `config.json` and
  `update.json` at the root, `state/` for `scheduled.json`, `watches.json`, `audit.jsonl*`,
  `tray.log`, `shortcuts.json`. `ACCESSIBLE_LINE_CONFIG` / `ACCESSIBLE_LINE_AUDIT` stay the
  only overrides (existing test behaviour unchanged). Route every caller through it:
  `config.default_config_path`, `schedule.default_schedule_path`, `watch.default_watch_path`,
  `audit.default_audit_path`, `gui/tray.log_dir`, the shortcut marker and working dir,
  `server._display_path`. Mutex names follow automatically (`winmutex.path_key` on the
  new, never-virtualized path); test that they derive from the new root.
- **Migration** `migrate.py`, run once before any store is built (server, tray,
  `accessible-line-settings`), under a session-wide mutex `winmutex.name_for("migrate", root)`,
  skipped when an override is set, done when `root/migrated.json` exists:
  - Sources: real `%APPDATA%\accessible-line\` and `%LOCALAPPDATA%\accessible-line\`
    (from `FOLDERID_RoamingAppData`/`LocalAppData`), and the virtualized copies at the
    physical path `%LOCALAPPDATA%\Packages\Claude_pzs8sxrjxfjjc\LocalCache\{Roaming,Local}\accessible-line\`
    (exact package family name, no glob).
  - Real files are moved (copy to temp in the root, verify, `os.replace`, then remove the
    source). `config.json`: the real one wins; if only a virtualized one exists, it is used
    (the user had only that one).
  - Virtualized copies (all of them: config, update, scheduled, watches, audit): deleted.
    User's decision (2026-12-19): no real use yet, so no merge and no legacy audit; the
    rate limit forgets those sends once (at most one hour). CHANGELOG says so.
  - Safety: only these named files, never a tree walk; refuse reparse points (`lstat`,
    `FILE_ATTRIBUTE_REPARSE_POINT`) on every path component; operate on physical paths only.
  - One audit event `state_migrated` with counts only, no names or paths.
  - After the marker exists: no more deleting. A cheap check that a legacy path exists
    (e.g. a 2.5.x server recreated it) only drives `get_status.config_warning =
    "legacy_config_present"` (fixed `Literal` in `results.py`).
- `get_status`: `config_path` / `audit_log_path` shown as `%USERPROFILE%\.accessible-line\...`
  built from the known root, or `<custom>` for override paths outside it.
- Mixed versions: a 2.5.x server keeps its old path until its agent restarts; it then sees
  an empty allowlist there (narrows, safe). CHANGELOG + README: restart every agent after
  updating. uvx caches are per host (the Claude app's cache is virtualized too): the
  self-updater updates only its own host; document in plan/014 note and AGENT-SETUP.
- `GLOSSARY.md`: "state root", "legacy config".
- Tests (tmp_path trees only; the function takes its roots as parameters): path routing,
  overrides, migration (real only, virtual only, both, rerun is a no-op, concurrent
  migrators + a load), reparse-point refusal, virtualized copies deleted, warning, display paths; one test that pytest never touches
  the real profile.

## Step 3: photos and videos (`line_ui.py`, `parsing.py`, `results.py`, `server.py`)
- Masked probe on the test group (never the real group beyond masked shape probes): the user sends a
  photo, a video and a file from their own account (the bot cannot send), dump
  the UIA subtree of those message items with names masked (`accessible-line-inspect`
  output to `.tmp/` only). Record shapes in `research/line-uia-tree.md` (synthetic only).
- If items carry a distinguishable kind (ClassName/structure, not localized text alone;
  en + zh-TW strings in `parsing.py` as fallback): add `media: "photo" | "video" | "file" |
  "sticker"` to a message, content-free (no file name, no alt text, no duration, because
  file names are user content and would need redaction). The placeholder text stays as is.
- Either way: tool descriptions for `read_messages`/`watch_chat` say images and videos are
  not readable, only marked; README "Known limitation" says the same.
- Tests: synthetic fixtures for each media kind, en + zh-TW.

## Step 4: docs
- `README.md` and `README.zh-TW.md`: move **Install** and **Connect your agent** right after
  the intro bullets/disclaimer; add the paste line, e.g. "Read
  https://github.com/tingtmu/accessible-LINE/blob/main/docs/AGENT-SETUP.md and set up
  accessible-line-mcp by following it."
- New `docs/AGENT-SETUP.md` (English, written for agents): install (`uvx`), register per
  client (from `research/cross-agent-config.md`), the shared config path and that the user
  (not the agent) edits the allowlist in the settings app, verify with `get_status`, known
  limits (background chat switching, media, Windows only, LINE ToS note). Steps an agent can
  run, and what to ask the user.
- `ROADMAP.md`: remove the three items; `CHANGELOG.md` 2.6.0; `GLOSSARY.md` if a new term
  (e.g. "stray config") is introduced; fix plan/014's note.

## Workflow (AGENTS.md)
Save as `plan/022-shared-config-media-docs.md` → Opus adversarial review of the plan → implement →
Sonnet verifier (pytest + `scripts/smoke.py` + a Claude Desktop vs Codex allowlist check)
→ Opus review of the diff → ruff, pytest, `scripts/privacy_check.py` → commit. Ask before
tag/release/registry publish.

## Verification
- Live: a Scheduled message and a Watch created from Claude Desktop are visible from Codex, and
  sends from both count toward one rate limit.
- `uv run --no-sync pytest`, ruff, pyright, `scripts/privacy_check.py`.
- Live: allow a chat in the settings app; `get_status` from Claude Desktop **and** from
  `scripts/codex_e2e.py` both list it and show the same expanded `config_path`; the
  virtualized copy is gone and one audit event is written.
- `scripts/smoke.py --auto-popout --hand-back` (Keep Memo) still passes.
- Media: `read_messages` on the test group returns the `media` field (or the documented
  limit) for the photo/video/file the user sent.
- Docs: a fresh Codex run given only the paste line reaches a working `get_status`.
