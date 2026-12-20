# plan/026 — Batch remove chats in the settings window

Status: implemented 2026-12-20; plan and diff reviewed (Opus); verified (Sonnet: pytest +
real-window walk, en/zh-TW, medium/xlarge). Diff-review fixes: a failed pending-save flush
stops the removal (stale/invalid status kept); a light highlight marks the keyboard-focus
row (selectmode="none" draws none) and Tab into the table focuses the first row. The Tk test
root moved to `tests/conftest.py` (one Tk per session: a second Tk loses cached images).
Refinement (user): clicking the chat name toggles the tick too (larger target).

## Context
The settings window's chat table removes "one at a time" as far as users can tell. The code
(`gui/window.py` `_remove_chat`) already deletes every Treeview-selected row, but Ctrl/Shift
multi-select is invisible, so nobody discovers it. Removal also autosaves at once with no
confirmation. Goal: a discoverable batch remove and "remove all", guarded against mistakes.

Decisions (with the user): checkbox column; "remove all" = Select all then Remove (no
separate clear-all button); confirm when removing 2+ chats; Delete key.
Why a checkbox column: it mirrors "Pick from LINE" (`gui/picker.py`: leading ○/● column,
Select all / Clear, "Add (n)" disabled at 0) and the table's click-to-toggle ✓ cells.

Adversarial plan review (Opus) done; its confirmed findings are folded in below.

## Design
Chat table (`_build_chats`):
- New leading column `pick` (heading `""`, `theme.px(36)`, `stretch=False`, as the picker),
  cells `○` / `●`. Click a `pick` cell toggles it (extend `_toggle_cell`; no save).
  **Space** toggles the focused row (`tree.focus()`) so keyboard users can tick rows.
- `selectmode="none"`: no second, competing selection highlight.
- Buttons: `從 LINE 挑選…` `新增` left; right: `全選`/`清除` (reuse `picker_select_all` /
  `picker_clear`; disabled when the table is empty) and `self.remove_btn` `移除（n）`
  (plain `移除`, disabled, at n=0). Refresh button state after reload, add, remove, toggle.
- Remove flow (`_remove_chat`), modelled on `restore_defaults` (window.py ~434-453):
  1. nothing ticked → status hint ("先勾選要移除的聊天"), return.
  2. flush any pending autosave first; keep `shown = self.snapshot`; capture ticked chat
     NAMES (not item ids).
  3. confirm with `ask_yes_no` when n >= 2 **or when triggered by the Delete key** (a ticked
     row may be scrolled out of sight). Text: count only, "移除這 n 個聊天？它們將無法再被讀取或傳送。"
  4. after Yes: if `self.snapshot is not shown` (a reload/save happened during the dialog)
     → `t("stale")`, remove nothing. Else delete rows whose name is in the captured set,
     `_schedule(0)`.
- Delete key on the tree = the remove flow (always confirms).
- Ticks are view state only, never saved. They survive own autosaves and Watching updates
  (autosave does not call `reload()`); they clear on an external config change, a stale
  save or Restore defaults — acceptable.
- Disable Remove while `snapshot is None` (invalid config), so rows can't vanish unsaved.

## Changes
- `gui/window.py`: `_TREE_COLS = ("pick", "name", *_CHAT_COLS, _WATCH_COL)`; `_form` drops
  `pick` (zip stays `strict=True`); `_names()` reads `tree.set(i, "name")`; prepend `"○"` at
  the insert sites (`_add_rows`, `reload`), **not** in `row_values` (keeps its 4-tuple and
  existing test); `_size_columns` adds `pick`; new `_toggle_pick`, `_select_all`,
  `_update_remove_buttons`; rewritten `_remove_chat`; bind `<space>`, `<Delete>`.
  No new helper module (one-liners stay inline).
- `gui/strings.py` (en + zh-TW): `remove_n` "Remove ({n})" / "移除（{n}）" (full-width, like
  `picker_add_n`), `remove_confirm`, `remove_none`; `chats_hint` mentions ○ and Space.
- `tests/test_gui_chats_remove.py` (reuse the `win` fixture pattern from
  `tests/test_gui_redact.py`, which patches `window.ask_yes_no`): 1 row removes and saves
  without prompt; 3 rows ask once and save; Cancel keeps rows; Delete key always asks;
  reload during the dialog → stale, nothing removed; `_save` round-trips with `pick`;
  `_names()` returns names; Select all ↔ Clear label; Remove disabled at 0.
- `plan/026-batch-remove-chats.md` (this plan); `ROADMAP.md` if listed.

Not touched: config/policy/MCP/review flow (removal only narrows; `model.build` copies the
review list, `widening_changes` flags grants only). No chat names in logs or dialogs.
Known limitation: Tk Treeview exposes little to screen readers; ○/● is likely not announced
as checked. The count in `移除（n）` and the confirm text help; noted, not solved here.

## Workflow & verification (AGENTS.md)
1. Save plan as `plan/026-batch-remove-chats.md`.
2. Implement.
3. Sonnet verifier: `uv run pytest`, ruff check + format check, then open the settings
   window (synthetic chats) and walk: tick 1 → Remove (no prompt); tick 3 → `移除（3）` →
   confirm → gone and `config.json` updated; Cancel; 全選↔清除; Space + Delete by keyboard;
   permission cells and Watching column still work; text-size change keeps layout.
   No live LINE smoke (no LINE/UIA change).
4. Opus adversarial review of the diff; fix confirmed findings.
5. ruff + pytest + `scripts/privacy_check.py` green → ask the user before committing.
