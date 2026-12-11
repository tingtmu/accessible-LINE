# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-11)
- 1.0.0 RELEASED: tag `v1.0.0`, PyPI `accessible-line-mcp` (wheel + sdist), GitHub Release
  created; `uvx --python 3.12 accessible-line-mcp` answers `initialize`. Release setup is
  done: PyPI trusted publisher (repo `release.yml`, environment `pypi`), GitHub environment
  `pypi` (required reviewer: the user; only `v*` tags). The user may tell Claude to approve
  the deployment with `gh api .../pending_deployments`.
- `@` in groups (plan/005): only `@` at the start or after a space opens LINE's mention list
  (live, 2-member group, zh-TW UI); `policy.mention_trigger` refuses exactly those. Re-check
  on a LINE update or in the English UI.
- The test group has 2 members (the user's own bot; names in Claude's memory only). Smoke:
  `scripts/smoke.py --chat <group> --group --send --at <first char of the bot's name>`.
  Keep Memo is not open in LINE right now, so its smoke fails with `switch_disabled`.

## Next
1. 1.x: structured MCP output, README.zh-TW, one more agent verified, audit rotation,
   pyright/coverage in CI. Next release: bump the patch/minor version per docs/RELEASING.md.

## Waiting on the user
- LINE UI is currently in 繁體中文 (switch back if wanted). The test group and Keep Memo
  hold `accessible-LINE ... smoke` test messages; delete if wanted.
- Optionally fill `.tmp/private-terms.txt` for `privacy_check.py`.

## Gotchas
- If `uv sync` ever fails with "Access denied": the `line` MCP server (started by Claude Code)
  holds `.venv\Scripts\accessible-line-mcp.exe` open. Use `uv run --no-sync ...` or
  `.venv/Scripts/python.exe -m pytest` meanwhile. `scripts/smoke.py` starts the server with
  the current interpreter, so it does not need `uv run`.
- Live tests must start with LINE in the background (`winapi.foreground_pid()` not LINE's pid).
- The smoke's last step expects `pending_review`; it writes a fresh `.tmp/smoke-config.json`.
  Changing `message_prefix` is a widening change too (sends then await review).
- Switching chats cannot be done in the background (it brings LINE to the front), so
  `read_opens_chat` / `switch_main_chat` default to `false`; chats must be popped out or open.
- Posted keys go to Qt's focus widget: always click the input and probe one char first.
- Cleanup posts End before Backspace: a click would move the caret into the text.
- Never print real chat names or messages, and keep the test group and bot names (in
  Claude's memory, not here) out of repo files. Use the shape-redacted helpers.
- `uiautomation` is imported only on the worker thread; it sets per-monitor DPI awareness.
- Plain `dict` tool returns give text JSON, not `structuredContent` (should-have item).
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
