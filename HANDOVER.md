# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-10)
- M0, M1 (read) and M2 (send) are implemented. M2 is committed locally on `main`; check
  `git status` / `git log origin/main..` for whether it was pushed.
- `send_message` posts a click, `WM_CHAR`s and Return to LINE's own window (`postinput.py`).
  Design and review outcomes: `plan/002-m2-send.md`. Live facts: `research/m2-send-options.md`.
- Live smoke `scripts/smoke.py --send` passed on Keep Memo (status `sent`, foreground and
  clipboard unchanged on every call). Opus reviewed both the plan and the diff; all confirmed
  findings are fixed.

## Found this session (important)
- **`read_messages` switching (row Invoke) brings LINE to the foreground.** Verified in the
  smoke: when another chat was open in the main window, the switch changed the foreground.
  This is the user's "LINE jumps to front" report, and it breaks the background hard rule.
  - Sends never switch (`switch_disabled`); the chat must be open in the main window or popped out.
  - Fix for reads (next task): replace the row Invoke with a posted click on the row's UIA rect
    (same mechanism as the input focus click), then verify the foreground stays unchanged.
    Needs a live test that opens a non-Keep-Memo chat: ask the user first (it marks it read).
- Sends refuse `line_in_use` while LINE is the foreground window, so the user's typing never
  mixes with ours. Ask the user to click elsewhere before live tests.

## Next
1. Fix the read-switch foreground bug above (posted row click), with a live check.
2. Then allow sends to switch again, behind the same foreground checks.
3. Live-verify: popped-out chat send; AutoSuggest (`@`) in a group (Return may pick a
   suggestion; the code then reports `send_failed` and cleans up only text that is ours).
4. ROADMAP items: zh-TW fixture, group headers ` (N)`, structured MCP output.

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
