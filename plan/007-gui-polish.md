# Plan 007: settings app polish (1.1.0)

## Context
The user's first look at the plan/006 settings app (2026-12-17) asked for:
1. Rounded corners instead of square boxes (minimal, moderate effort).
2. A text size the user picks in the app: small / medium / large / extra large.
3. Approval entries a non-developer understands. Today the review list, the confirm dialog
   and the menu show raw strings such as
   `2026-12-17T04:48:11+00:00 agent (update_settings): rate_limit.per_hour raised`.
4. A cleaner shield in the app icon (shape only).

## Decisions
- **Rounded widgets, self-drawn** (`gui/rounded.py`, no new dependency). ttk cannot round
  corners, so a `tk.Canvas` draws a 9-slice background: four anti-aliased corner images
  (Pillow, supersampled) plus flat canvas rectangles for the edges, so a resize costs no
  image work.
  - `RoundCard`: a `tk.Frame` with the canvas `place`d behind a padded `body` frame. The
    frame's size still comes from `pack` propagation, so no manual size bookkeeping. Card
    titles move inside the card (no label on the border).
  - `RoundButton`: a canvas sized from its font. Keyboard focusable (Tab), Space/Return
    activate, focus ring, hover and disabled states; variants primary / soft / accent.
  - ttk Treeview, Entry, Checkbutton, Combobox stay as they are.
- **Text size**: `Settings.font_size` (`small|medium|large|xlarge`, default `medium` =
  today's sizes). Human-only like `start_tray`: not in `UPDATABLE_KEYS`, so
  `update_settings` refuses it. Fonts are Tk named fonts (the theme's styles point at
  them), so a change re-renders the window and the picker at once; `theme.set_size` also
  rescales Treeview row height and button/card padding, and `rounded.refresh_all()`
  redraws the rounded widgets. A dropdown in the window's header.
- **Plain-language review** (`gui/changes.py`, pure, unit-tested): parse each entry
  (`<stamp> agent (<tool>): <change>`) and render it from en / zh-TW templates, e.g.
  "The AI agent raised the hourly sending limit (was 30, now 40 messages per hour)".
  Values come from the entry: `policy.widening_changes` now appends `(before -> after)` to
  raised/lowered numbers. Stays a list of strings (the config format and `get_status` do
  not change; old entries render without values). An entry that does not parse is shown
  as it is, never an error. Chat names shown are allowlist names already in config.json.
  `message_prefix changed` shows the current prefix from the settings on screen.
- **Confirm dialog**: a small Tk dialog (`gui/dialogs.py`) instead of the native message
  box, so it follows the text size; it says in plain words what approving means. Focus
  starts on "Not now" so a stray Enter does not approve.
- **Toast**: still a count only (privacy), plainer wording.
- **Icon**: same colours and symbols; the shield becomes a smooth, symmetric shield
  (curved top, straight sides, curved sides to a point), and the icon is drawn 4x and
  downscaled so it is crisp at 16/32/64 px.

## Files touched
`config.py` (font_size), `policy.py` (values on raised/lowered), `gui/{rounded.py (new),
changes.py (new), dialogs.py (new), theme.py, window.py, picker.py, strings.py, icon.py}`,
`tests/`, `CHANGELOG.md`.

## Tests (synthetic data only)
- `changes.describe` for every widening kind in en and zh-TW, old-format entries, unknown
  and malformed entries (no crash, raw text back), chat names with brackets.
- `widening_changes` values; `update_settings` refuses `font_size`; font_size validation.
- en/zh string tables have the same keys and placeholders.

## Risks
- Tk canvas text is not exposed to screen readers any better than ttk was; keyboard use is
  kept (Tab focus, Space/Return).
- A 1.0.x server cannot read a config holding `font_size` (already in the upgrade note).
- Old review entries keep their developer wording in `get_status` (agents only).
