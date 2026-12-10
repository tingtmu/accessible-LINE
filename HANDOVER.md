# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-10)
- M0, M1 (read), M2 (send) done. All seven 1.0 "must" items are done or prepared; version is
  bumped to 1.0.0 (pyproject, `__init__`, uv.lock, CHANGELOG `[1.0.0] - 2026-12-10`).
  Commits are local on `main`: check `git log origin/main..` (nothing has been pushed).
- Item 4: popped-out chat root class is `ChatWindow`; fixture `tests/fakes.py:popout_root`.
- Item 3: LIVE FINDING: a group header is `"<name>, <N person|N people>"` (zh-TW `N人`), not
  `" (N)"`. Groups are opt-in (`"group": true` in config.json) and popped-out only: the
  window's UIA title must be the bare name (tells a group from a contact named like the
  suffix; the virtualized chat list cannot). `plan/004-group-headers.md` has the rejected
  first design.
- Item 1: the test group has one member and shows no `@` suggestions, so mentions were NOT
  verified live. Decision: `@`/`＠` in a group is refused (`mention_text`). Live check -> 1.x.
- Item 2: zh-TW dump done (same tree, only Names differ); `parsing.py` already handled it.
- Live smokes passed after the final design (zh-TW UI): `--chat <group> --group --send` in a
  popped-out group (refused without `--group`) and `--chat "Keep筆記" --send` for the 1:1
  self-chat (its name follows the UI language). Opus reviewed the diff twice; findings fixed.
- Wheel built (`uv build --no-sources`) and `uvx --from <wheel>` answers `initialize`.

## Next
1. Release (the user): PyPI pending publisher + GitHub `pypi` environment, check the name
   `accessible-line-mcp` is free, then follow `docs/RELEASING.md` from step 5 (steps 2-4 and
   7 are already done locally). Ask before pushing or tagging.
2. 1.0.x / 1.x: live-verify `@` mentions with a 2+ member group (then maybe allow them),
   structured MCP output, README.zh-TW, one more agent verified, audit rotation,
   pyright/coverage in CI.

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
