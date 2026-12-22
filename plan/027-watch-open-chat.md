# 027: Watch while a chat is popped out or open

## Context
A Watch pauses (`chat_open`) whenever its chat is popped out or shown in the main window, because
plan/019 assumed LINE marks messages read there at once. The main use case hits this every time:
the Agent sends or reads (auto pop-out leaves the window open), then watches for the answer.

**The assumption is wrong on LINE 26.6** (live, 2026-12-22, test group, masked read-only probe,
English UI):
- Popped-out window **unfocused**: another member's message raised the chat-list badge None → 1, and it
  stayed 1 for the remaining ~150 s of the probe. The user also saw it unread on the phone.
- Own message (typed with the window focused): no badge.
- Matches one outside source (Appllio, 26.6.0.4004): read only once the window is focused.
- Not verified: main window's chat with LINE in the background; popped-out 1:1; focusing the
  window clears the badge (the probe ended first).

So keep the unread count as the only signal. LINE itself counts only others' messages, so there
is no own-vs-other parsing, name matching, message diffing or stored text.

## Changes after review and the gate probe (2026-12-22)
- Later probes confirmed the pop-out result and the same for a group shown in the main window:
  badge None → 1 behind, cleared on focus. One rule for both windows, as planned.
- `list_watches` reports `chat_open` seen at any time during its wait (review finding 1).
- A group shown only in the main window would be popped out by `read_messages`: the tool text
  says to ask the user instead (finding 2).
- Accepted limits: a preview that starts with a bare number can look like a badge (finding 3);
  a count that drops and returns to the same value between polls does not fire (finding 4).

## User decisions (2026-12-22)
- Main case: Agent sends, then waits for the answer.
- Chat focused by the user: the Watch pauses; the Agent is told to call `read_messages` itself
  (the window is open, so nothing pops out). No automatic `replied`. This replaces the earlier
  "fire without a toast" answer, given before the probe.
- Answer arrived before the Watch existed: create it as usual, plus an `already_unread` warning.
- Polling stays ~20 s.

## Changes
No new tool, setting, dependency or `watches.json` field.

1. **`line_ui.py` `LineUi.unread_counts`**: remove the open/popped-out short-circuit. Always take
   the count from the row. Return `"chat_open"` only when the count is 0 **and** the foreground
   window is a LINE window whose header names the chat (`self._desktop.foreground_window()` +
   `header_token(_chat_panel(root), name) is not None`). `header_token`, not `shows_chat`, so a
   group shown in the main window also pauses; today it silently never fires. A look-alike
   contact name can only cause a harmless pause. A row that is not shown or is ambiguous stays None.
2. **`watch.py` `apply_poll`**: on `"chat_open"` also set `last_unread = 0` (no badge, all read),
   so an old higher baseline cannot hide the next message. Other codes keep the baseline.
3. **`server.py`**
   - `watch_chat`: on `chat_open`, baseline 0 and `paused="chat_open"`; on a count > 0, add the
     warning `already_unread`.
   - `WATCH_DESCRIPTION`: an open window is fine while the user is not in it; on `chat_open` call
     `read_messages`; on `already_unread` read first, it may already be the answer.
   - `list_watches` docstring: same `chat_open` advice. `read_messages` docstring: drop "new
     messages are read as they arrive and a Watch pauses".
4. **Texts**: `errors.py` `chat_open`; `gui/strings.py` `watch_paused_chat_open` (EN "you are in
   this chat", zh-TW 「你正在看這個聊天」).
5. **Docs**: README and README.zh-TW (Watching, `auto_popout`), GLOSSARY (**Mark as read**: on
   pop-out or focus, not merely while open), `research/line-behaviors.md` (probe result),
   ROADMAP (remove the item), CHANGELOG, HANDOVER. Save this plan as
   `plan/027-watch-open-chat.md`, with a one-line pointer in plan/019.

## Known limits (documented)
- A message read before the next poll (user focuses the chat, or reads on the phone) is missed.
- If hand-back is off or fails after a pop-out, the chat keeps the focus: paused `chat_open`
  until the user moves to another window.
- The main window must still not be minimized. An older running tray keeps the old behaviour.

## Order
1. **Gate probe first** (read-only, masked, with the user): an allowlisted 1:1 shown in the main
   window with LINE in the background, and a popped-out 1:1 if available; then focus the window
   and check that the badge clears. If the main window does mark read in the background, keep
   `chat_open` for a chat shown there and lift the pause for popped-out windows only.
2. Adversarial plan review (Opus subagent), then implement.
3. Verifier (Sonnet subagent), adversarial diff review (Opus), fix confirmed findings.
4. Commit when the checks are green. Ask before any release.

## Verification
- Unit tests (`tests/test_watch.py`, `tests/fakes.py`):
  - popped out / shown in main, unfocused: count returned, a rise fires once
  - focused with no badge: `chat_open`, baseline 0; focused with a badge: the count
  - group shown in the focused main window pauses
  - baseline 3 → focused → unfocused with count 1 fires
  - `already_unread` present for count > 0, absent for 0
  - another LINE chat or another app focused: no pause
  - rewrite the three existing `chat_open` tests that encode the old assumption
- `pytest`, `ruff check`, `ruff format --check`, pyright, `scripts/privacy_check.py`. Use
  `.venv/Scripts/python.exe` or `uv run --no-sync` (HANDOVER gotcha).
- Live E2E: `.tmp/watch_e2e.py <test group>` with the group **popped out and unfocused**; the user
  triggers the bot from the phone. Expect `replied`, one toast, LINE still in the background and
  the message still unread. Then focus the window: expect `chat_open`; leave it: expect it to resume.
- `scripts/smoke.py` still passes.

## Result (2026-12-22)
Live E2E passed on the test group: popped out and unfocused, watch created, bot trigger sent by
the server, `replied` 21 s later. `unread_counts` on live LINE: `chat_open` with the chat in front,
the count again after leaving it (pop-out and main window). Not run live: a 1:1 chat.
