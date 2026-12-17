# 009: hand_back_focus on by default, "Restore defaults" in the settings app

## Why
- Hand-back was verified live (2.0.0): after an Auto pop-out the user's window gets the
  foreground back. With it off, every Auto pop-out leaves the user in LINE, which is the
  surprising behaviour; the user wants it on by default.
- The settings app has no way back to the shipped defaults after experimenting.

## Changes
1. `config.Settings.hand_back_focus` defaults to `True`. Still human-only (not in
   `UPDATABLE_KEYS`). It only acts after an Auto pop-out, and `auto_popout` stays off by
   default, so a fresh install still never brings LINE forward or calls `SendInput`.
   Existing config.json files keep their stored value (every field is written on save), so
   current users are unaffected until they reset or change it.
2. Settings app: a "Restore defaults" button (General card). After a confirm dialog it
   writes `Settings()` defaults for every setting **except** the chat allowlist (`chats`)
   and `agent_changes_to_review`, which are kept as they are. Logic in `gui/model.py`
   (`reset(base) -> Settings`, unit-tested); the write goes through the same hash-checked
   `model.save`, so an agent's write in between makes it fail as stale, as any edit.
   Resetting may turn sending off (`send_enabled` default false); the dialog says so.
3. Docs: AGENTS.md hard rule wording (hand-back "default on, acts only after the opt-in
   auto_popout"), README, CHANGELOG (Unreleased), ROADMAP.

## Not doing
- No migration of existing configs (the user's own config already has it on).
- Reset does not touch the allowlist: chats are the user's data, not settings.

## Tests
- `Settings().hand_back_focus is True`; `update_settings` still refuses it.
- `model.reset`: settings back to defaults, `chats` and review list unchanged; saving it over
  a changed file raises `config_changed_externally`.

## Review (Opus, plan stage)
No blockers. Applied: (1) an agent can turn `auto_popout` on (recorded for review), which
now also enables the hand-back and its zero-move `SendInput`: said so in AGENTS.md and in
the `auto_popout` review text; (2) the reset dialog also names dry run, prefix and limits
going back to defaults; (3) a pending typed edit is dropped before the dialog opens.
Docs: README, CHANGELOG, research/foreground.md.
