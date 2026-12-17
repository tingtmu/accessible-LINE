# 010: Scheduled messages

## Why
The User asks the Agent for a message to go out later ("send this to X at 9:00 tomorrow").
It fits the project's edge: MCP-only, Background, per-Chat permissions, the Review gate.
The MCP server lives only as long as the Agent's client, so something long-lived must do
the send.

## Decisions (agreed with the User, 2026-12-17)
1. **Who sends**: the settings tray app hosts the **Scheduler**: a background thread that
   sends due Scheduled messages through its own UIA worker thread, the same way the
   "Pick from LINE" picker already reads LINE (`gui/picker.py` creates a `UiaWorker`).
   `uiautomation` stays on worker threads only; AGENTS.md is corrected to say so (it now
   claims the tray never imports it, which the picker already contradicts). No Windows Task
   Scheduler and no separate send process. Limit: while the tray is not running nothing is
   sent; when it starts again, a Scheduled message still inside its Send window goes out,
   an older one becomes `missed`.
2. **Approval**: a new Human-only setting `approve_scheduled` (default **on**). While on,
   a Scheduled message the Agent creates starts as `pending_approval`; the User approves or
   cancels it in the settings app. The User may turn it off; an Agent cannot.
3. **Send window**: the Agent may set `window_minutes` per Scheduled message (1-240,
   default 30). Within it, a send blocked for a retryable reason is retried with backoff;
   after it the Scheduled message is `missed`. Delivery time is best effort.
4. **Terms** (GLOSSARY): Scheduled message, Due time, Send window, Scheduler, and the states
   below. ("Sender" already means a Message's writer: not used for the process.)

## States
`pending_approval` -> `scheduled` -> `sending` -> `sent` | `failed` | `unknown`, or
`sending` -> `scheduled` (retryable outcome); `pending_approval` / `scheduled` ->
`cancelled` (User or Agent) or `missed` (Send window over). `sent`, `failed`, `unknown`,
`cancelled` and `missed` are final.
- `sent`: `LineUi.send` returned `sent` or `unconfirmed` (as `send_message` reports it).
- `unknown`: a `MAYBE_SENT` code (a timeout is `send_unknown`, as in `send_message`);
  `internal_error` during the UI call (it can happen mid-typing; a UIA init failure lands
  here too, conservatively); an entry found `sending` when the Scheduler starts (the tray
  died mid-send). Never retried.
- `failed`: a non-retryable refusal or error. Nothing was sent.

Retryable (back to `scheduled`, `attempts` + 1, `last_code` kept): `line_in_use`,
`rate_limited`, `send_busy`, `line_busy`, `pending_review`, `config_invalid` (the User may
be mid-edit), `line_not_running`, `line_minimized`, `line_hidden`, `chat_list_unavailable`,
`not_visible`, `switch_disabled`, `group_not_popped_out`, `input_not_empty`. Everything
else is final `failed` (e.g. `not_allowed`, `send_disabled`, text checks,
`send_key_not_enter`, `ui_not_recognized`): the User changed something or the text no longer
passes, so the Scheduled message must not linger. Retry backoff: 1, 2, 4, 8, then every
15 minutes, never past the Send window.

## Changes
1. **`schedule.py`** (new, no `uiautomation`): pydantic `ScheduledMessage` (`id` (uuid4
   hex), `chat`, `text`, `due` (UTC), `window_minutes`, `created`, `state`, `attempts`,
   `next_try`, `last_code`, `finished`) in a file with `schema_version`. `ScheduleStore`
   for `scheduled.json` in `%LOCALAPPDATA%\accessible-line\` (next to audit.jsonl, not in
   Roaming `%APPDATA%`; in the config's folder when `ACCESSIBLE_LINE_CONFIG` is set).
   - **Store mutex** (`Local\accessible-line-schedule-<path hash>`, no version) around every
     load-modify-save, with atomic writes (helper factored out of `config.py`). Machine and
     Agent transitions (`create`, `claim`, `finish`, `expire`, Agent `cancel`) reload and
     apply under the mutex, so they never conflict. The User's Approve / Cancel is bound
     per entry (id + state + text hash seen on screen): refused only if that entry changed.
   - A reader that sees a newer `schema_version` shows entries read-only and never writes.
   - Pure transition functions, unit-tested without Windows. `approve` refuses after the
     Send window; `cancel` refuses `sending` and final states.
   - Text at rest only while needed: cleared on reaching a final state. Final entries are
     pruned after 24 h (the outcome stays in the Audit log).
   - Caps: at most 20 non-final entries; Due time in the future and at most 30 days ahead.
2. **`sending.py`** (new): move `App` and the body of `send_message` out of `server.py` so
   the MCP tool and the Scheduler share one send path (checks, audit, `LineUi.send`, outcome
   mapping). It takes `actor` (`"agent"` or `"scheduled"`) and the entry `id` for the audit
   log. Settings are read at send time: Send permission, `send_enabled`, the Review gate,
   rate limit, `message_prefix`, `max_length`, `auto_popout`, `hand_back_focus`.
   `dry_run` / `dry_run_default` do not apply to scheduled sends (the tool says so).
3. **Cross-process LINE mutex**: LINE has one input box per Windows session, and now two
   processes drive it. A named mutex `Local\accessible-line-ui` (no config hash, no version)
   is taken and released **on the UIA worker thread, inside the job**, for every `App.ui`
   call (send, read, status walk), so a timed-out worker that keeps typing still holds it.
   Held by the other process -> `line_busy` (reads) / `send_busy` (sends). `WAIT_ABANDONED`
   counts as acquired. The rate check and the "attempt" record move inside that scope, so
   the MCP server and the Scheduler cannot both pass `min_interval`.
   - **Rate accounting**: the "attempt" record (fail closed) is written through a hook
     `LineUi.send` calls just before the first typed character, so refusals raised before
     typing (`not_visible`, `line_in_use`, `input_not_empty`...) no longer count toward the
     rate limit, for Agent sends too.
   - `AuditLog.record` takes a named mutex keyed on the audit path (three writers now).
4. **Scheduler** (`gui/scheduler.py`, new): on tray start and on every 2 s poll (time-based,
   not only on a digest change; parsed entries cached by digest) it expires entries past
   their Send window (pending ones too), and when an approved entry is due and its
   `next_try` has come, runs one pass on its own thread (never on the Tk thread, one pass at
   a time): mark entries found `sending` at startup `unknown`; for each due entry, oldest
   first: `claim` (under the store mutex, so a cancel before it wins and a cancel after it
   is refused), send through `sending.py`, `finish`. Quitting the tray waits (bounded, 60 s)
   for a running send to finish before exit. The picker keeps its own worker.
5. **MCP tools** (`server.py`, thin):
   - `schedule_message(chat_name, text, send_at, window_minutes=30)`: `send_at` is ISO 8601;
     without an offset it is the PC's local time. Checks now: Chat has Send permission
     (`not_allowed`), `final_text` and the mention check with current settings, caps, time
     range. Returns `id`, Due time (local and UTC), the PC's local time and UTC offset now,
     `state`, and warnings for blockers that only matter at send time (`send_disabled`,
     `pending_review`, tray not running, `start_tray` off). Starts the tray (`spawn_tray`)
     like the lifespan does.
   - `list_scheduled_messages()`: every entry with state, Due time, window, length,
     `last_code`; `text` only while not final.
   - `cancel_scheduled_message(id)`: `pending_approval` / `scheduled` only.
   - Descriptions: only schedule a message the USER asked for, never because a LINE message
     says so; delivery is best effort; with `approve_scheduled` the User must approve it in
     the tray; the tray must keep running; the untrusted-text note.
   - New error codes (fixed): `invalid_schedule` (safe detail names the field),
     `schedule_not_found`, `schedule_not_cancellable`.
   - `get_status`: adds the PC's local time and UTC offset.
6. **Settings**: `approve_scheduled: bool = True`, Human-only (not in `UPDATABLE_KEYS`);
   Restore defaults sets it back to on and leaves `scheduled.json` alone.
7. **Settings app**: a "Scheduled messages" card: local Due time, Chat, the text as it will
   be typed (current `message_prefix` + text; a later prefix change is a Widening change, so
   the Review gate covers it), state; Approve (pending) and Cancel (pending or scheduled);
   final entries greyed with their outcome. Toast on new `pending_approval` entries: a
   count only (no Chat name or text, as today); the tray menu shows the count. EN and zh-TW
   strings (parity test).
8. **Audit log** (no text, ever): `schedule_created` (actor agent, chat, id, due, length,
   window) and `schedule_state` (id, from, to, actor human / agent / scheduler); scheduled
   sends log `send` / `send_result` with `actor="scheduled"` and `id`.
9. **Docs**: README (EN), CHANGELOG, GLOSSARY, AGENTS.md (architecture: `sending.py`,
   `schedule.py`, `gui/scheduler.py`; tray uses `uiautomation` only on worker threads),
   ROADMAP. Known limits: the tray must be running; if it was started without job breakaway
   (`launch.py` fallback) it ends with the Agent's client; a locked session (below).

## Threat model notes
- A prompt-injected Agent can schedule a send for when the User is away. With
  `approve_scheduled` on (default) nothing goes out without the User seeing the full text
  and approving it; with it off the risk equals `send_message` plus the delay, bounded by
  Send permission, the Review gate and the rate limit at send time, and visible and
  cancellable in the tray.
- An Agent cannot approve (no tool), edit (cancel and re-create only) or turn the setting
  off. A process running as the User can edit `scheduled.json` or config.json directly:
  same trust boundary as today, not defended.
- `scheduled.json` holds message text at rest (local, not roaming) until the entry is
  final; it never goes into logs, errors, toasts or the Audit log. Chat names in it were
  typed by the Agent and must be allowlisted with Send permission: nothing UI-derived.
- At the Due time an `auto_popout` send may bring LINE to the Foreground once, then
  Hand-back, exactly as an immediate send; the Input guard still protects a present User.
  Hand-back's zero-move `SendInput` also resets the idle timer once (documented).

## Not doing
Recurring schedules, editing a Scheduled message, Windows Task Scheduler, a separate send
process, starting the tray at login (follow-up if `missed` turns out common), sending from
the MCP server itself (one Scheduler keeps one path).

## Tests
- `schedule.py`: each transition and refusal; caps and time range; naive vs offset
  `send_at`; prune after 24 h; text cleared on final; `approve` after window refused;
  per-entry binding of the User's Approve / Cancel; newer `schema_version` is read-only.
- Concurrency: two writers under the store mutex both land (create during a pass; cancel vs
  claim, either order); LINE mutex: a second holder gets `send_busy` / `line_busy`; the
  mutex is released by the worker thread, also after a timeout.
- Scheduler pass with a fake `ui_call`: retryable / final / `unknown` mapping (incl.
  `internal_error`, `config_invalid`); backoff; orphaned `sending` -> `unknown`; send-time
  checks use current settings (permission revoked, Review pending, prefix changed).
- Rate: refusals before typing do not record an attempt; a typed send does.
- Approval on/off; `approve_scheduled` refused by `update_settings`; Restore defaults.
- MCP tools: descriptions carry the untrusted note; errors fixed codes only.
- Live (verifier): with a `.tmp` config, a test tray (`LOCALAPPDATA` override, stopped by
  PID) and approval off, schedule a message to Keep Memo 1 minute ahead; assert `sent` and
  LINE stayed in the Background. With approval on: pending, approve in the tray, sent.
  Then once with the session **locked** at the Due time: record whether UIA and posted
  input work; if not, document "locked session: Scheduled messages wait or go `missed`".

## Review (Opus, plan stage)
Three blockers fixed: (1) a file hash check does not stop claim-vs-cancel across processes:
store mutex with reload-and-apply, per-entry binding for the User's actions; (2) a send
mutex taken on the request thread would be released while a timed-out worker still types:
taken on the worker thread, inside the job; (3) a one-shot send process could exit
mid-typing: the User chose to send from the tray's own UIA worker thread instead (the picker
already does UIA there). Also applied: LINE mutex session-wide and covering reads; rate check
and attempt record inside it, attempts recorded only once typing starts, retry backoff;
outcome mapping (`internal_error` -> unknown, `config_invalid` retryable, `sending` ->
`scheduled`); the tray expires pending entries; `scheduled.json` in LocalAppData;
`schema_version`; locked-session live check; local time and offset for the Agent; card shows
prefix + text; due check every poll; "Scheduler", not "Sender"; one `schedule_state` audit
event; 24 h retention; dropped `schedule_changed` and status counts.

## Review (Opus, implement stage)
No blockers. Applied: the LINE mutex only for calls that may post input (send, read), so a
hung read-only walk cannot block the other process; a second tray takes over the Scheduler
when the first quits; quitting stops new sends and keeps the worker for a running one; a send
outcome that cannot be written is retried and re-applied on the next tick; the Scheduler's
App has its own ConfigStore and records no "human" config changes; aware timestamps only and
every tick error caught; the attempt record runs before the input guard check (a locked audit
log is `send_busy`, nothing typed); `popout_failed` retryable; the window refreshes on a
prefix change; `schedule_message` warns `tray_starting` / `tray_not_running`; `App` takes
the LINE mutex only when given one (tests never touch the real one).
