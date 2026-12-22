# 019: Watch (tell me when X replies)

Superseded in part by plan/027 (a popped-out chat can be watched).

Status: implemented, awaiting live E2E (Opus review 1 folded in: the design moved from reading the chat to reading
the chat list). Replaces ROADMAP "Monitor and notify new messages" and "Track replies".

## Need
The user asks friend X something important and wants to know as soon as X answers, without
waiting by hand and without the answer drowning in LINE's own notifications. An agent can
also act on the answer (e.g. book a table once X names a time). No new dependency, no
always-on agent: the tray app, which already runs, does the polling.

## Shape (user decisions, 2026-12-19)
A **Watch** is a one-shot wait for the next incoming message in one allowlisted chat:
- `watch_chat(chat_name, hours=24)`: the chat must be allowlisted with `read`. `hours` is
  1–168. At most 5 active watches (`too_many_watches`); one per chat (`already_watching`).
  It never opens, switches or pops out a chat.
- The tray's **Watcher** reads LINE's **chat list** every ~20 s. A watch fires when the
  chat's **unread count rises** above the last value it saw.
  - Own messages never raise it, so in a 1:1 chat a rise means X wrote.
  - In a group, any member counts. The agent reads with `read_messages`; others' messages
    start with `<sender>, ` (plan/018 §1).
  - On a rise: state `replied`, and a Windows toast "New message in <chat>" with no text and
    no sender.
- `list_watches(wait_seconds=0)`: reads `watches.json` only, never LINE. With
  `wait_seconds` (≤ 50), it returns as soon as any watch changes state, so an agent loop
  costs one call per ~50 s. It also returns `watcher_running` (Watcher mutex held) and
  warnings: `tray_not_running`, plus `line_minimized` / `not_visible` from the last poll.
- `cancel_watch(watch_id)`.

Why the chat list (Opus review): reading it does not open the chat, so nothing is marked
read. It needs no pop-out. It is not fooled by Read markers, duplicate messages or a main
window the user switched to another chat. Only an integer leaves `line_ui.py`.
`LineUi.list_chats` already parses unread counts (`parsing.parse_row`).

Known limits (tool description + README):
- The main window must not be minimized (a minimized window has no tree). The watch pauses
  until it can read again.
- A chat that is open and focused in LINE has its messages read at once, so its unread
  count does not rise. Watching suits a chat that is not open.
- A reply that the user reads on the phone within one poll interval can be missed.
- A row scrolled out of the list or hidden by a search pauses the watch. A chat with a new
  message moves to the top of the list, so this is rare.

## Code
- `watch.py` (new, no `uiautomation`), mirroring `schedule.py`:
  - `watches.json` next to `scheduled.json`, written atomically under a named mutex, with
    `extra="ignore"` and `SCHEMA_VERSION`.
  - Fields: id, chat, created, until, state (`watching`, `replied`, `expired`,
    `cancelled`), last_unread (`int | None`), paused (`str | None`, the last pause code),
    last_poll, finished.
  - Pure functions:
    - `create`
    - `cancel`
    - `apply_poll(watch, unread | code, now)`: rise detection; on the first successful read,
      `last_unread` becomes the baseline.
    - `housekeep`: expire at `until`; prune final entries after 24 h.
  - A tray result is applied only while the entry is still `watching` (claim pattern, as in
    `schedule.update`).
- `line_ui.py`: `LineUi.unread_counts(names) -> dict[str, int | None]` reads the main window's
  chat list only, for allowlisted names: 0 for a row with no badge, None for a row that is
  not visible. It posts no input, so it takes no LINE mutex (pure UIA read, as `App.ui`
  allows). Ambiguous rows (two rows match one name) give None.
- `sending.App.unread(names)`: a worker call without the LINE mutex.
- `server.py`: the three tools.
  - `watch_chat` reads the current unread count once, so the baseline is right at creation.
    It warns `line_minimized` / `not_visible` when it cannot, and the tray then takes the
    baseline on its first read.
  - `start_tray` is requested as for `schedule_message`.
  - Descriptions: untrusted text, one-shot, the limits above, and that the watch reports a
    new message, not its content.
- `gui/watcher.py` (new): ticks from `tray._poll`. Only one tray acts (named Watcher mutex,
  like the Scheduler). Every ~20 s, when any watch is active, it reads all watched chats in
  one worker call on a helper thread.
  - Codes `line_not_running`, `line_minimized`, `line_hidden`, `chat_list_unavailable` and
    any unknown code set `paused` and are retried; nothing becomes final from an error.
  - It checks the allowlist again on every poll and cancels a watch whose chat lost `read`.
  - On `replied`: one toast, audit `watch_replied`.
- Audit events: `watch_created`, `watch_cancelled`, `watch_replied` (chat name and id, as for
  sends; no text).
- GLOSSARY: Watch, Watcher. README and README.zh-TW: one section each, mentioning that
  toasts can show on the lock screen (chat name only). ROADMAP: both items done.
- No new `Settings` key, so older servers and trays are unaffected. Older trays don't run a
  Watcher, and `watcher_running` says so.

## Tests
- `apply_poll`:
  - baseline on first read
  - rise fires; equal or drop does not
  - drop then rise fires
  - None/codes pause and resume
  - expiry; claim after cancel
- Store: 5-watch cap, `already_watching`, concurrent writers.
- `unread_counts`: fakes with badges, no badge, row not shown, ambiguous rows,
  non-allowlisted rows never returned.
- Watcher with a fake App: toast once, pause codes, allowlist removal, one active tray.
- Server: permission checks, the `wait_seconds` cap, warnings.

## Live E2E
1. Watch the real group (read only, user-approved), which is not open in LINE.
2. Wait for any member's message.
3. Check that the toast appears and the state becomes `replied`, with LINE kept in the
   background and nothing marked read. The unread count in LINE must stay.
4. Negative check: Keep Memo, where own messages never raise the count.
