# 018: LINE spikes (own vs other, main-window wheel, search box, z-order, zh-TW read mark)

Status: in progress (live spikes, LINE 26.6, English UI). Each spike has a gate. If the gate
fails, the item is parked in ROADMAP "Not planned" with the reason. Findings go into
`research/line-behaviors.md` / `research/foreground.md` with synthetic names only.

## 1. Own vs other messages (prerequisite for plan/019 Watch)
Probe results (test group):
- Every message item spans the full list width. Rects carry no alignment cue.
- UIA AutomationId, HelpText, ItemStatus and ItemType are empty.
- Own messages are marked only once read (`, Read[ N]` after the time). An own message
  nobody has read yet looks like any other message: `<body>, <time>`.
- System lines look like `<name>, <name> joined the group., <time>`.
- Masked probe of a real group (read only, user-approved, 2026-12-19): **others' messages are
  `<sender>, <body>, <time>`**, own ones `<body>, <time>[, Read N]`, date separators
  `<Month d, yyyy>`. The sender display name is a prefix that LINE writes, but a body can
  imitate it (an own unread `X, hi` reads like a message from X). Acceptable for a
  notification, which never acts on the text.
- 1:1 chats are not probed yet (the only allowlisted 1:1 chat is Keep Memo, a self chat).

Gate: passed for groups via the sender prefix. Watch matches "a new item that starts with
`<sender>, ` and has no Read marker", where the sender is given by the agent (groups) or
defaults to the chat name (1:1, to be confirmed by a masked probe of a 1:1 chat).

## 2. Main-window wheel scrolling
- `read()` scrolls older history only for popped-out sources (`_POPPED_SOURCES`).
- Probe: the main window had no chat open. A chat must be open there (clicked by the user;
  switching from code brings LINE forward) to probe a posted `WM_MOUSEWHEEL` to the main
  HWND.

- Probe (2026-12-19, chat clicked open by the user): three posted notches to the main HWND
  moved the last item 408 px, posted notches back reached the bottom, and the foreground
  stayed put. Another app's window covered the point: like pop-outs, only a LINE window over
  the point is a reason to skip.

Gate: three posted notches move the last item and scrolling back reaches the bottom, with
the foreground unchanged. **Passed.** If it passes, add `main_window` to the scroll-eligible sources
(same hit-test and input guard).

## 3. Search box (find chats not in the visible list)
- UIA `ValuePattern.SetValue` on the search `Edit LcTextField` filters the list
  (101 → 4 rows, the target included) but **brings LINE to the foreground**. Fails the gate.
- A posted click on the field plus posted `WM_CHAR` to the main HWND, with LINE in the
  background, **passes**: the foreground stayed put, the field held the query, the list
  filtered to 4 rows with the target, and posted Backspaces cleared it (back to 101 rows).

Gate: the field filters with the foreground unchanged. **Passed.** So:
- `_locate` falls back to it when a chat is `not_visible`, only under `auto_popout` (opening
  the found row brings LINE forward anyway).
- The search text is always cleared afterwards, behind the input guard.

## 4. z-order after hand-back
- Probe: `SetWindowPos(line_hwnd, insert_after, 0,0,0,0, SWP_NOSIZE|SWP_NOMOVE|
  SWP_NOACTIVATE|SWP_NOOWNERZORDER)` on LINE's three top-level windows returned success,
  and the foreground stayed on the user's window. **Gate passed.**
- Design:
  - Before an `auto_popout` jump, record the first visible top-level window above LINE's
    main window (`GetWindow(GW_HWNDPREV)`, skipping LINE's own and invisible windows).
  - After a successful `hand_back_focus`, place each LINE top-level window right below it,
    bottom-most first, with the flags above.
  - Skip the step if that window is gone or is a LINE window, or if LINE is in the
    foreground (never `HWND_BOTTOM`, research/foreground.md).
- Hard-rule change (user approved): AGENTS.md and `winapi.py` allow this one
  `SetWindowPos(SWP_NOACTIVATE)` on LINE's own windows, only right after a successful
  hand-back.
- Live E2E: `smoke.py --auto-popout --hand-back` with a chat that is not popped out. Check
  that the foreground stays on the user's window and that LINE sits below the recorded
  window.

## 5. zh-TW read mark
**Confirmed** (2026-12-19, zh-TW UI): own read messages are `<body>, 下午 6:13, 已讀 1`. Dates
are `2026年12月17日`, the group header is `<name>, 2人`. The parser handles all three (fixture
test in `tests/test_parsing.py`). Note: Keep Memo is `Keep筆記` in the zh-TW UI, and an
allowlist entry must use the name the UI shows.

Original note: `parsing._READ_MARK` already accepts `已讀( N)?`, unverified. The user switches LINE to
Traditional Chinese, we dump one own read message's shape (test group), and add a synthetic
fixture plus a test. Also confirm the zh-TW date separator and time shapes in the same dump.
