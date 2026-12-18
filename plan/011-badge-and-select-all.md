# 011: attention badge, and select all in "Pick from LINE"

## Why
- Scheduled messages wait for the user's approval (plan/010) and agent config changes wait
  for review, but the only signals are a one-time toast and menu text. The user wants a
  persistent cue: a red dot with a number on the tray icon and in the settings window.
- "Pick from LINE" adds chats one click at a time and always read-only; the user then
  clicks Send per row. Importing many chats is tedious.
- A group in the picker shows only the word "Group"; LINE itself shows `name (3)`.

## Changes

### A. Attention badge
1. **Count** = Scheduled messages in `pending_approval` + agent config changes to review
   (`TrayApp.pending` + `TrayApp.count`, both computed today in `gui/tray.py`). One helper
   `TrayApp._update_badge()` runs from both poll paths and acts only when the total changes.
2. **Tray icon**: `gui/icon.py:image(size, badge=0)` draws a red dot at the top right with
   `1`-`9`, or `9+`, supersampled like the rest of the icon. Font: Pillow's default
   bitmap-free font loaded with `ImageFont.load_default(size=...)` (Pillow >= 10.1, no font
   file to package). `self.icon.icon = icon.image(64, total)`.
3. **Tooltip**: `self.icon.title` = app title + `"N waiting for you"` (zh-TW `N 項待處理`)
   while N > 0, so the number is readable even when the 16 px icon is not.
4. **Default action** (double-click / default menu item): if Scheduled messages wait for
   approval, open the Scheduled messages window; otherwise the settings window (as today).
   Menu items keep their own counts.
5. **Settings window**: the "Scheduled messages" button shows the pending count while > 0
   (`sched_open_pending`: "Scheduled messages (2 to approve)", red). `SettingsWindow.
   set_pending(n)`; the tray calls it on change and when it opens the window. Config
   review keeps its existing review card.
6. Counts only, never chat names or text (same rule as the toasts).

### B. Pick from LINE
1. **Select all / Clear** button (one button, label toggles): picks every row currently
   shown under the search filter that is not already in the allowlist; Clear unpicks those
   rows. Pure helper `picker.selectable(chats, query, existing) -> list[str]` (the same filter
   `_fill` uses) so it is unit-tested without Tk.
2. **Add asks once**: a 3-button dialog `dialogs.ask_choice(parent, title, text, choices)`
   (generalises `ask_yes_no`; focus starts on Cancel, Escape / close = Cancel).
   Text: "Add N chats. The agent can read them." Buttons: **Read only**, **Read and send**,
   **Cancel**. `on_add(chats, send)`; `SettingsWindow._add_rows(chats, send=False)` sets the
   Send cell. Sending is still gated by `send_enabled`, rate limits and scheduled approval.
   The dialog replaces any separate bulk confirm.
3. **Group member count**: `parsing.member_count(token) -> int | None` reads the digits of a
   `_MEMBER_TOKEN` match (en `3 people`, zh-TW `3人`, `成員 3`). `row_candidate` returns
   `(name, members)` with `members` None for a non-group; `pickable_chats` returns
   `{name, group, members, popped_out}` (popped-out windows use `header_token`). The picker
   shows `name (N)` for a group with a count, the bare name otherwise; the Treeview iid and
   the stored name stay the bare name. The picker's "Group" kind text is dropped; the kind
   column keeps "already added". Names only, never previews (unchanged).
4. The settings table is unchanged (its Group column stays toggleable). The count is live
   LINE data and is not stored in config.json.

## Not doing
- No count in the settings table (would need a live LINE read or stale stored data).
- No badge on the Windows taskbar (the settings window has no taskbar overlay API in Tk).

## Tests
- `icon.image(64, 0)` has no red pixel; `badge=1` and `badge=12` (`9+`) have red at the
  top right and the base icon is unchanged elsewhere.
- `member_count`: en singular/plural, zh-TW forms, non-token -> None.
- `row_candidate` members for group / 1:1 rows; `pickable_chats` (fake tree) carries
  `members`.
- `picker.selectable`: honours the query (casefold) and skips existing names.
- `_add_rows` send flag: a pure `model`-level helper for the row values if Tk is in the way.
- Strings parity EN / zh-TW (existing test).
- Tray badge total and default action logic as pure functions (`badge_total`,
  `default_target(pending)`).

## Live
Sonnet verifier: unit tests, ruff, privacy check, `scripts/smoke.py --send`; a test tray
(.tmp config + LOCALAPPDATA, stopped by PID) with a pending scheduled message: red "1",
tooltip, double-click opens Scheduled messages; picker on the sanctioned test group shows
`(N)`, Select all honours the search, Read and send sets both cells. Then the user's
real-tray test.

## Opus plan review (applied)
- A2: a large dot (~30/64, overlapping the corner) with one digit 1-9; 10+ shows a plain dot
  (a "9+" is unreadable at 16-24 px); the tooltip has the exact count. Font: embedded
  TrueType via `load_default(size=)` (falls back to the bitmap font without FreeType),
  centred with `anchor="mm"`.
- A4: pystray fires the default item on a single left click. Implemented as
  `default=` callables: the Scheduled messages item is default while approvals wait, else
  Open settings (the bold menu item always says what the click does). No new command.
- Threading: icon/title updates run on the Tk thread, only after `icon.visible`, only on
  change (one `_update_badge()` at the end of `_poll`), like the existing `notify`.
- A5: `RoundButton.set_text(text)` + `set_variant(name)` with an `"alert"` variant (red);
  `set_pending` no-ops when the button does not exist.
- B1: button label "Clear" iff the selectable rows are non-empty and all picked; disabled
  when none; recomputed in `_fill` and `_toggle`. Add shows the total: "Add (N)", so hidden
  picks are never a surprise. Cancel in the dialog keeps the picker open with its picks; the
  dialog is parented to the picker.
- B2: "Read only" is the accent button, "Read and send" soft, focus on Cancel;
  `ask_yes_no` becomes a wrapper over `ask_choice`.
- B3: `row_candidate` accepts a member token only at `parts[1]`, or at `parts[2]` when
  `parts[1]` is an unread count (a preview "3人" must not become a count). Residual: a 1:1
  row whose first preview segment is exactly a member token still looks like a group
  (display-only, user-visible, same as before). `group = members is not None`.

## After the real-tray test
The corner dot's digit was too small to read at tray size. While something waits, the whole
icon is now a red rounded square with the count in large white type (1-9, "9+" above),
readable at 16 px; the app's normal icon returns at 0. The tooltip keeps the exact count.
