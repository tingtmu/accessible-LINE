# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-10)
- M0, M1 (read) and M2 (send) are implemented and committed locally on `main`; check
  `git log origin/main..` for whether they were pushed.
- `send_message` posts a click, `WM_CHAR`s and Return to LINE's own window (`postinput.py`).
  Design and review outcomes: `plan/002-m2-send.md`. Live facts: `research/m2-send-options.md`.
- Live smoke `scripts/smoke.py --send` passed on Keep Memo (status `sent`, foreground and
  clipboard unchanged on every call). Opus reviewed both the plan and the diff; all confirmed
  findings are fixed.
- The same smoke passed with Keep Memo popped out (source `popped_out_window`, `sent`).
  Keep Memo is popped out on the user's LINE now.

## Found this session (important)
- **Switching chats cannot be done in the background.** UIA Invoke on a chat-list row
  switches but brings LINE to the front. A posted click on the row does not switch, and also
  brings LINE to the front (research/m2-send-options.md).
- So `read_opens_chat` / `switch_main_chat` now default to `false`, and sends never switch.
  Chats must be popped out (or LINE's 個別視窗 option) or already open in the main window.
  Existing config files keep their saved values; the user's config now has both `false`.
- Sends refuse `line_in_use` while LINE is the foreground window. Ask the user to click
  elsewhere before live tests.

## Next
1. Live-verify AutoSuggest (`@`) in a group (Return may pick a suggestion; the code then
   reports `send_failed` and cleans up only text that is ours).
2. ROADMAP items: zh-TW fixture, group headers ` (N)`, structured MCP output.

## Waiting on the user (optional)
- Approve the `line` server in Claude Code if it is still "Pending approval".
- Trust the project in Codex. Codex integration is unverified.
- Switch LINE to 繁體中文 once for a redacted zh-TW dump.
- Optionally fill `.tmp/private-terms.txt` for `privacy_check.py`.
- Keep Memo holds `accessible-LINE ... experiment/smoke` test messages; the user can delete them.

## Gotchas
- Live tests must start with LINE in the background (`winapi.foreground_pid()` not LINE's pid).
- The smoke's last step expects `pending_review` (disabling `dry_run_default` is a widening
  change). It writes a fresh `.tmp/smoke-config.json` each run.
- Posted keys go to Qt's focus widget: always click the input and probe one char first.
- Cleanup posts End before Backspace: a click would move the caret into the text.
- Never print real chat names or messages. Use the shape-redacted helpers.
- Experiment scripts in `.tmp/` (`m2_probe.py`, `post_click_focus.py`, `post_exp.py`) guard
  `__main__`.
- `uiautomation` is imported only on the worker thread; it sets per-monitor DPI awareness.
- Plain `dict` tool returns give text JSON, not `structuredContent` (roadmap item).
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
