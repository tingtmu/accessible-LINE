# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-10)
- M0, M1 (read), M2 (send) done. 1.0 items 5, 6 and 7-prep done, committed locally on `main`
  (check `git log origin/main..` for whether they were pushed). Plan/outcome: `plan/003-1.0-prep.md`.
- Item 5: `send_message` refuses any line break with `multiline_text` (policy.py).
- Item 6: `winapi.line_version()` reads LINE.exe's file version; `compat.py` holds the tested
  series (26.6, baseline 26.6.0.4004); `get_status` shows version/support/warning (warning
  only). A main window with a changed layout fails closed (`ui_not_recognized`, status
  `main_window: "unrecognized"`); `_is_popout()` keeps the main window from passing as a chat.
- Item 7 (prep only, nothing published): dist renamed to `accessible-line-mcp`, metadata,
  `CHANGELOG.md`, `docs/RELEASING.md`, `.github/workflows/release.yml` (tag-triggered, runs
  CI, trusted publishing), `uv build` in CI. Wheel + `uvx --from <wheel>` verified locally.
  Version is still 0.1.0 (do not bump to 1.0.0 before items 1-4).
- `uv sync` was run after the rename and the `line` MCP server connects again (verified in a
  fresh session: version 26.6.0.4004, `supported`). Two local commits are not pushed yet.
- Live smoke `scripts/smoke.py --send` passed on Keep Memo (popped out) after these changes:
  read ok, real send `sent`, `multiline_text` refused, foreground/clipboard unchanged.

## Next
1. 1.0 items 1-4 in `ROADMAP.md` (all need the user's LINE): AutoSuggest `@` in a group,
   zh-TW fixture, group header ` (N)`, popped-out window class fixture.
2. Release (the user): PyPI pending publisher + GitHub `pypi` environment, then follow
   `docs/RELEASING.md`. Check the PyPI name `accessible-line-mcp` is free.
3. Should-have: structured MCP output, README.zh-TW, one more agent verified, audit rotation,
   pyright/coverage in CI.

## Waiting on the user
- Switch LINE to 繁體中文 once for a redacted zh-TW dump (item 2).
- Optionally fill `.tmp/private-terms.txt` for `privacy_check.py`.
- Keep Memo holds `accessible-LINE ... experiment/smoke` test messages; the user can delete them.

## Gotchas
- If `uv sync` ever fails with "Access denied": the `line` MCP server (started by Claude Code)
  holds `.venv\Scripts\accessible-line-mcp.exe` open. Use `uv run --no-sync ...` or `.venv/Scripts/python.exe -m pytest` meanwhile. `scripts/smoke.py`
  now starts the server with the current interpreter, so it does not need `uv run`.
- Live tests must start with LINE in the background (`winapi.foreground_pid()` not LINE's pid).
- The smoke's last step expects `pending_review`; it writes a fresh `.tmp/smoke-config.json`.
- Switching chats cannot be done in the background (it brings LINE to the front), so
  `read_opens_chat` / `switch_main_chat` default to `false`; chats must be popped out or open.
- Posted keys go to Qt's focus widget: always click the input and probe one char first.
- Cleanup posts End before Backspace: a click would move the caret into the text.
- Never print real chat names or messages, and keep the user's test group name (it is in
  Claude's memory, not here) out of repo files. Use the shape-redacted helpers.
- `uiautomation` is imported only on the worker thread; it sets per-monitor DPI awareness.
- Plain `dict` tool returns give text JSON, not `structuredContent` (should-have item).
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
