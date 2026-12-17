# Plan 008: Send while LINE is in front, scroll for older messages, cleaner message fields

## Context
The 2026-12-17 live test with Haiku (1.1.0) showed two blockers:
1. **Foreground.** `auto_popout` pops a chat out, LINE jumps to the front, and the send stops
   with `popped_out_retry`; the retry then fails with `line_in_use` until the user switches away.
   The agent gave up. The user wants sends to work even when LINE is in front.
2. **History.** `read_messages` only returns what LINE has loaded (32 msgs); it cannot scroll,
   and `limit` caps at 100.
Also: `time` is often null, the "Read" marker is mixed into the text, and reply quotes duplicate
the original text.

Research done in planning (Opus + Sonnet agents; saved to the repo in Step 1):
- **The jump cannot be stopped or undone from outside LINE.** A *posted* row click (no UIA, no
  foreground rights to pass on) also brings LINE forward, so LINE's own code activates itself;
  Qt 6.6.3's `AlwaysActivateWindow` path (`AttachThreadInput` → `BringWindowToTop` →
  `SetActiveWindow`) ignores the foreground lock. Our worker is 5–6 processes below the
  foreground app and holds no rights, so `SetForegroundWindow(prev)` would fail (lock timeout
  is infinite here); every reliable restore is a hack (`AttachThreadInput`, fake Alt) or breaks
  rules (minimize). → Accept the jump; make the send safe while LINE is in front.
- With LINE in front, Qt reads modifiers via `GetKeyState` (real keyboard): a held Shift/Ctrl
  changes our posted keys, and the user's own typing lands in LINE's input.
- **Scrolling:** LINE's message `LcListView` has no ScrollPattern / ScrollItem / RangeValue
  scrollbar (live inspect; Qt's UIA bridge has no scroll provider). Best candidate: a posted
  `WM_MOUSEWHEEL` to LINE's top-level HWND, lParam = list centre (screen coords; Qt maps it,
  never reads the real cursor; wheel path does no activation). Needs live probes.

User decisions (2026-12-17): send in front only when the user is idle; `limit` up to 300 with
auto-scroll; do the message-field cleanup now. One Opus reviewer reviewed this plan (approve
with changes; all 13 findings folded in) and one Opus reviewer will review the diff.
Accepted trade-off: a chat shorter than `limit` gets two empty scroll bursts per read (no
per-window cache: not worth the state).

## Approach

### Step 0 — live probes (scratch scripts in `.tmp/`, LINE test group / Keep Memo only)
Each probe logs foreground hwnd/pid, cursor pos, clipboard sequence, `LASTINPUTINFO.dwTime`
before/after; never prints names or text (hash/shape only).
- **S1 wheel, popped-out window, LINE in background:** post +120 ×3–5 at the message list's
  UIA rect centre. Measure: Text item count growth, first-item hash change, foreground unchanged.
- **S2 same in the main window** (a posted click on the chat list jumped; the message area may not).
- **S3 persistence:** after scrolling up, post the same notches down (+ extra); do loaded items
  stay in the tree? Does the last item return to view (rect inside list rect)?
- **S4 burst sizing / top detection:** how long until new items appear; does growth stop at the
  start of the chat.
- **S5 overlap:** main window overlapping the popped-out list centre — which window scrolls
  (Qt routes wheel by `windowAt(globalPos)`, not by the posted HWND).
- **M1 message shapes** (redacted, en + zh-TW UI): own msg with/without Read marker (1:1 and
  group "Read N"), received in 1:1 and group, reply quote, photo/sticker, system notice; and
  whether any Text item has children / LegacyIAccessible fields that mark sender, own-vs-other,
  read state or a reply quote.
- **R1 hand-back after a pop-out jump:** record `GetForegroundWindow()` before `_popout`;
  right after the `ChatWindow` appears, call `SetForegroundWindow(prev)` once (no
  `AttachThreadInput`, no keys). Log the return value, `GetLastError`, and the foreground
  200 ms later; repeat 3×. Expected to fail (foreground lock: only the foreground process may
  give the foreground away, our worker is not it, lock timeout is infinite here). If it
  reliably works → Step 2b without input; if not → R2.
- **R2 zero-move fallback (user-approved 2026-12-17):** after the jump, `SendInput` one
  `INPUT_MOUSE` with `MOUSEEVENTF_MOVE`, dx=dy=0 (relative: no cursor move, no button), then
  `SetForegroundWindow(prev)` once. Measure: cursor position unchanged, no click/hover side
  effect, foreground back on `prev`, clipboard unchanged; repeat 3×. Works → Step 2b with
  the zero move; fails too → both dropped, the one jump per chat is accepted, user told.
  All results go to `research/foreground.md`.
(No posted click on the header pop-out Button: it sits next to "Start a call", and the jump
is accepted anyway.)
Gates: if S1 fails or S1/S2 move the foreground, scrolling is limited to what works (e.g.
popped-out windows only) or dropped, and the user is told before going on. If S3 shows items
unload, the read returns only what is loaded at the top and never joins partial reads
(identical items make de-duplication unreliable).
Record all results in `research/line-behaviors.md` (scroll + shapes) and a new
`research/foreground.md` (the Opus findings above, with citations).

### Step 1 — save plan as `plan/008-foreground-scroll-fields.md`; update AGENTS.md hard rules
- PostMessage input may include `WM_MOUSEWHEEL` (scrolling the message list).
- Sending while LINE is the foreground window is allowed only behind the input guard below
  (user-approved 2026-12-17); still never take focus/foreground ourselves.
- Rewrite the `auto_popout` exception: the send now continues in the same call after the
  pop-out (no more "a send never types in that call (popped_out_retry)").

### Step 2 — input guard (`winapi.py` read-only + `line_ui.py`)
- `winapi.py`: `last_input_tick()` (GetLastInputInfo), `tick_count()` (GetTickCount, uint32
  math), `keys_down()` (GetAsyncKeyState high bit for Shift/Ctrl/Alt/LWin/RWin and
  L/R mouse buttons — a held drag passes an idle test). `dwTime` is the primary signal
  (compare with `!=`); the key check is secondary (it returns 0 on failure).
- `line_ui.py`: small `InputGuard` (injected like `foreground_pid`, faked in `tests/fakes.py`):
  - `begin()`: always records `dwTime` (so a user alt-tabbing into LINE mid-send is caught);
    if LINE is the foreground, first waits ≤5 s for ≥1.5 s idle and no key down, else
    `line_in_use`.
  - `check()`: if LINE is the foreground and (`dwTime` changed or a key is down) →
    `line_in_use`. LINE in the background: no idle requirement (unchanged 1.1 behaviour; the
    user working in other apps must not block sends).
- `send`: replace `_require_background()` / `_line_in_foreground()` with `begin()` before the
  probe char and `check()` before every chunk; the final read-back, `check()` and `enter()`
  run back to back with nothing in between (a keystroke slipping into that gap gives
  `unconfirmed`/`send_failed`, acceptable).
- `_fail` cleanup: the guard decides whether to **abort**, never whether to **clean up**.
  Clean whenever the value is still ours, the chat is still shown and no key is held; with
  LINE in front, delete in batches of 5 with a read-back each (at most a few user characters
  at risk), else batches of 50 as now. Leftovers → `input_changed`, as now.
- Remove `popped_out_retry`: after `_popout`, require exactly one matching window, then reuse
  `read()`'s stability logic (input Edit + message list present, two identical reads, short
  draft wait as for `main_window_switched`) within ≤3 s, then continue the same send (source
  `popped_out_now`). Delete the code from `errors.py`; update `line_in_use` text ("user is
  active in LINE; nothing was sent, retry later"), `SEND_DESCRIPTION`, `ready_to_send`'s
  `will_pop_out` note, README.

### Step 2b — only if R1 or R2 works: hand the foreground back after a pop-out
- New setting `hand_back_focus` (default **off**, human-only like `font_size`: not settable
  through MCP `update_settings`; toggle in the settings app with a plain-language line, e.g.
  "After LINE pops a chat out, give the screen back to the window you were using").
- `_popout` records `prev = GetForegroundWindow()` and `dwTime`. When the call that popped
  out ends (after its read/send, in finally), if `prev` still exists, is visible, is not
  LINE's, and `dwTime` is unchanged (the user did nothing): R1 path → `SetForegroundWindow
  (prev)` once; R2 path → the zero move (only if R1 alone failed), then `SetForegroundWindow
  (prev)` once. Ignore failure; never retried; never for any other window.
- The zero move lives in a tiny new `focusback.py` (the only `SendInput` in the codebase,
  one call site, no cursor move, no keys, no buttons); `postinput.py` stays PostMessage-only.
- AGENTS.md hard rule: "never take the foreground; with `hand_back_focus` on, may hand it
  back once to the window the user had before an auto_popout jump, using at most one
  zero-distance relative mouse move via SendInput".
Why there is no "make LINE background" tool otherwise: no legitimate API does it
(`SetWindowPos(HWND_BOTTOM)` leaves LINE active — the user's typing would go into a hidden
LINE; minimizing makes the chat unreadable; `AttachThreadInput`/fake Alt are banned), and
with the input guard sends no longer need LINE in the background.

### Step 3 — scrolling (`postinput.py`, `line_ui.py`, `server.py`)
- `Poster.wheel(hwnd, screen_x, screen_y, notches)`: posts `WM_MOUSEWHEEL`, wParam
  `(120·n & 0xFFFF) << 16` (no MK flags), lParam signed screen coords; point must be inside
  LINE's window rect (like `click`).
- `LineUi.read` scrolls only when all hold: loaded count < `limit`; the current last item is
  inside the list rect (the user has not scrolled up to read something — never move their
  place); the guard allows it (`begin()` with a short wait; if the user is active in LINE,
  skip scrolling, not fail); `WindowFromPoint(list centre)` → `GetAncestor(GA_ROOT)` is the
  target HWND or a non-LINE window (else another LINE window would get the wheel).
  Loop: burst of up-notches at the list centre, wait (bounded) for growth; stop at
  `count ≥ limit`, two bursts without growth (`reached_top: true`, best effort), a failed
  `check()`/hit-test, or a ~10 s budget. Read the items at the top, then scroll back down
  (total up-notches + margin) until the *current* last item is in view (new messages may have
  arrived). Scroll-back runs in try/finally after the first wheel.
- Concurrency: an `app.scrolling` flag (like `app.sending`) is set while a read may scroll; it
  stays set if the worker thread is abandoned on timeout, and `App.ui` refuses other calls
  with a `busy` code meanwhile, so no call reads mid-scroll.
- `server.py`: `MAX_LIMIT = 300`; a read-specific timeout of 30 s (shared `UI_TIMEOUT`
  unchanged); output drops the constant `rendered_only` (breaking, listed in CHANGELOG) and
  adds `reached_top` and `scrolled` (bool). Audit records the count only, as now.

### Step 4 — message fields (`parsing.py`, `line_ui._messages`)
Message text is untrusted: a received message ending in ", Read, 9:10 PM" must not become
`read: true` (implying the user wrote it) or lose words. So:
- `time`: fix the null-time cases from M1 (e.g. a trailing time after/before the marker) only
  where the shape is fixed by LINE, not by the body.
- `read`, `untrusted_reply_to`, `sender`: added only if M1 finds a structural signal (child
  elements, LegacyIAccessible fields, separate items). If M1 finds only text patterns, the
  text stays unsplit and the field is not added; the plan reports that to the user.
- Send confirmation (`_is_new_last` compares parsed text with `final`) must keep working: test
  that a sent text ending in ", Read" or a time-like suffix still confirms.
Strings stay en + zh-TW in `parsing.py`; synthetic fixtures only.

### Step 5 — tests, docs, release prep
- Unit tests (fakes): guard (idle wait, dwTime change mid-send aborts and the text is still
  cleaned, key down, LINE background unaffected, background→foreground mid-send caught);
  send after pop-out in one call (and refused on two matching windows); wheel loop (growth,
  top reached, budget, scroll-back always runs, skipped when user active / user scrolled up /
  hit-test fails); `busy` while scrolling; new parsing shapes.
  Update `test_popout.py`, `test_send.py`, `test_server.py` for removed `popped_out_retry`.
- `scripts/smoke.py`: add a read with `limit` > loaded count (asserts growth + view restored +
  foreground/cursor/clipboard unchanged) and a send with LINE in front while idle.
- CHANGELOG `[Unreleased]` (→ 1.2.0: behaviour change + output fields), README tool docs,
  HANDOVER at session end.

## Critical files
`src/accessible_line/line_ui.py`, `postinput.py`, `winapi.py`, `parsing.py`, `server.py`,
`errors.py`; if Step 2b ships: new `focusback.py`, `config.py`, `server.py` (human-only
setting), `gui/` toggle; `tests/fakes.py`, `tests/test_send.py`, `tests/test_popout.py`,
`tests/test_server.py`, `tests/test_parsing.py`; `scripts/smoke.py`; `AGENTS.md`,
`research/foreground.md`, `research/line-behaviors.md`, `CHANGELOG.md`, `README.md`.
Reuse: `_wait_until`, `LivePoster._post`/`click` bounds check, `message_names`, `Node.rect()`,
`tests/fakes.py` FakeLine (`fg_pid`).

## Verification
1. `uv run ruff check . && uv run ruff format --check .`, `uv run pytest`.
2. Sonnet verifier: unit tests + live `scripts/smoke.py` (test group / Keep Memo):
   - read with limit 150 in a popped-out chat → count grows past the loaded 30–40, view back
     at the bottom, foreground/cursor/clipboard unchanged with LINE in background;
   - send with `auto_popout` to a chat not popped out → one call, `sent`, no retry;
   - send with LINE in front, user idle → `sent`.
   - if Step 2b shipped: `hand_back_focus` on, auto_popout send → foreground returns to the
     previous window, cursor position unchanged; with it off → no SendInput call at all.
   - Needs the user at the keyboard (an agent must not inject keys): LINE in front while the
     user holds Shift, or types during the send → `line_in_use`, input left empty. I will ask
     the user to do these two by hand.
3. Opus adversarial review of the diff; fix confirmed findings.
4. `uv run python scripts/privacy_check.py`; commit (no push/release unless asked).

## Step 0 results (2026-12-17)
- R1 works from a shell process but fails from a console-less one (how MCP servers run,
  found in the live smoke after review); R2 (one zero-distance `SendInput` mouse move, then
  `SetForegroundWindow`) works there and is shipped in `focusback.py`. LINE jumps twice
  during a pop-out and the pop-out itself counts as input: the hand-back waits for the new
  window, then asks for 0.3 s without input and no key held.
- S1/S3/S4: posted wheel scrolls popped-out windows in the background (also when covered by
  another app); one message per notch (Qt clamps a big delta to one page); scrolling up loads
  older history (65 → 113); loaded items stay after scrolling back. Rects are reliable for
  top/bottom detection. S2 (main window) not probed → auto-scroll only in popped-out windows.
- M1: message items carry no structure (no children, empty LegacyIAccessible fields). So
  `sender` and `untrusted_reply_to` are NOT added. Own messages end with `<time>, Read[ N]`
  after LINE's time suffix → `time` fixed and `read: true` added from that suffix only.
Details: `research/foreground.md`, `research/line-behaviors.md`.
