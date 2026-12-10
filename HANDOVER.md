# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-10)
- M0 and M1 are done and pushed to `main` (https://github.com/tingtmu/accessible-LINE).
- Read-only tools are available, and `send_message` is not registered yet.
- **M2 is unblocked.** A background send path was verified live on Keep Memo, which was
  open in the main window. Details are in `research/m2-send-options.md`:
  1. Post `WM_MOUSEMOVE`, `WM_LBUTTONDOWN` and `WM_LBUTTONUP` to LINE's top-level
     `Qt663QWindowIcon` HWND, at the input Edit's UIA rectangle converted with
     `ScreenToClient`. This puts Qt focus on the input, and the real cursor never moves.
  2. Post `WM_CHAR` per char, read the Value back, and require an exact match.
  3. Post Return (`WM_KEYDOWN`/`WM_CHAR`/`WM_KEYUP`) to send.
  4. On failure, clear the input with posted Backspace.

  The foreground window and the clipboard did not change.
- **Do not use UIA `SetValue` or `SetFocus` on the input.** Both bring LINE to the foreground
  (LINE's own reaction, not Qt). This was also the cause of the user's "LINE jumps to front"
  reports.
- LINE's send key must be **Enter**. A posted Alt+Enter arrives as a plain Enter, because Qt
  reads modifiers via `GetKeyState`. The user has it set to Enter now.
- The user approved the hard-rule change, which is now in AGENTS.md: PostMessage to LINE's
  window is allowed, and SendInput, the cursor, focus and the clipboard are not.
- Uncommitted: AGENTS.md, ROADMAP.md, `plan/002-m2-send.md` (marked superseded in part),
  `research/m2-send-options.md` and this file. Run `scripts/privacy_check.py`, then commit.

## Next
1. Remaining probes, in Keep Memo only:
   - CJK and emoji via `WM_CHAR`. Surrogate pairs are posted as two UTF-16 units.
   - A long text and a `\n` in the text (a posted Return sends, so a newline needs another way
     or must be rejected).
   - Popped-out chat window.
   - LINE minimized or hidden. The click needs a valid rect, so this is likely an error
     `line_minimized`.
   - Speed of typing 1000 chars.
2. Rewrite `plan/002-m2-send.md` around the PostMessage path. Keep the Opus-review safety
   items: abort flag, no send after a timeout, fail-closed audit, `dry_run`, rate limit,
   prefix, and a TOCTOU header re-check. Then run an Opus adversarial review.
3. Implement, run the verifier (unit tests and live smoke), review the diff, and commit.
- M1 follow-up: check whether reading (switching chat via row Invoke) also brings LINE to the
  foreground, which the user reported. If it does, use a posted click on the row instead.

## Experiment scripts (`.tmp/`, gitignored)
- `post_click_focus.py`: the full verified flow. It waits for the user to click LINE, then
  switch away.
- `post_send_bg.py`: typing and press, with an optional UIA SetFocus.
- `post_exp.py`: post helpers and key lParams.
- `setvalue_fg.py`: shows that SetValue foregrounds LINE.
- All scripts guard `__main__`, so they are safe to import.

## Waiting on the user (optional)
- Approve the `line` server in Claude Code if it is still "Pending approval".
- Trust the project in Codex. Codex integration is unverified.
- Switch LINE to 繁體中文 once for a redacted zh-TW dump.
- Optionally fill `.tmp/private-terms.txt` for `privacy_check.py`.
- Keep Memo now holds a few `accessible-LINE ... experiment/send` test messages. The user
  can delete them.

## Gotchas
- Live experiments must start with LINE in the background. Have the script wait for
  `GetForegroundWindow()` not in LINE's HWNDs, and ask the user to click elsewhere and keep
  hands off.
- Posted keys go to Qt's focus widget. Always probe with one char, or read back, before
  posting Return.
- Never print real chat names or messages. Use the shape-redacted helpers.
- In Bash, long heredocs with mixed quotes can fail. Write a scratch script instead.
- `uiautomation` is imported only on the worker thread.
- `UiaWorker.call` does not cancel a timed-out future (the M2 plan has the fix).
- Plain `dict` tool returns give text JSON, not `structuredContent` (roadmap item).
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
