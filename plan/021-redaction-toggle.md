# 021: Redaction toggle in the settings app, and 2.5.0 follow-ups

Status: planned. 2.5.0 shipped `redact_messages` read-tolerant (plan/016, plan/014 rule):
saves omit it while it is at its default, and there is no GUI control. Now that 2.5.0
servers can read the key, 2.5.1 may write it.

## 1. Write `redact_messages`
- `tests/fixtures/settings_keys_released.json`: release `2.5.0`, add `redact_messages`.
  2.5.0 servers read it (`extra="forbid"` accepts known keys).
- `config.py`:
  - Remove `READ_ONLY_KEYS` and the omit-at-default logic in the dump, so saves write the
    key like any other.
  - Update the comment.
- Old servers (2.4.0) on the same config would now refuse it (`extra="forbid"`). The
  plan/014 rule accepts that: one release has passed. CHANGELOG notes it (update every
  client that shares `config.json`).
- `tests/test_config_policy.py`: replace `test_redact_messages_is_read_only_this_release`
  with a test that the key is saved and kept.

## 2. GUI toggle (human-only)
- `gui/window.py` General card gets a checkbox `redact_messages`:
  - EN "Hide likely secrets in messages from the AI agent (recommended)"
  - zh-TW "對 AI agent 隱藏訊息中疑似機密的內容（建議開啟）"
- It is saved through the GUI model like the other flags.
- Turning it off is a human act, so no review entry is created.
  - `policy.widening_changes` already reports an agent turning it off; agents cannot change
    it (`redact_messages` is not in `UPDATABLE_KEYS`).
  - Check that a GUI save does not add a review entry.
- `gui/changes.py` / `model.reset`: Restore defaults sets it back to on (that only narrows),
  and the reset text mentions it.
- Strings in EN and zh-TW (parity test).

## 3. Small follow-ups
- Chat-name length cap: `ChatRule.name` gets `max_length=100`.
  - LINE caps group names at 50; this leaves room for custom display names.
  - `set_chat_permission` and the GUI add-chat path report the fixed error (existing
    validation path).
  - Reading a config with a longer name fails validation. Check whether any user could have
    one; if that is unclear, cap only at the tool and GUI entry points, not the model.
- README / README.zh-TW: one sentence on audit-log rotation (5 MB, three older files),
  where the audit log is described.
- The pyright ignores stay. Each has a reason (third-party stubs, ctypes), and removing them
  would add code without value.

## Verification
pytest, ruff, pyright, privacy_check; screenshot of the General card (EN, zh-TW) with a `.tmp`
config; a live smoke (read redaction on by default).

## Review 1 (Opus) folded in: overrides sections 1-3 where they differ
- **Section 1 dropped.** Keep `READ_ONLY_KEYS` and the omit-at-default dump. The file
  holds `redact_messages` only when the user turned it off, so 2.4.0 servers keep working
  while it is on. A file with `false` fails closed on 2.4.0 (`config_invalid`, no send, no
  data loss), and 2.4.0 never redacts anyway. CHANGELOG: "Turning redaction off writes
  `redact_messages: false`; servers older than 2.5.0 then report `config_invalid`: update
  them." Rename the comment / test so they no longer say "this release". The fixture stays
  at 2.4.0.
- **Name cap only at entry points.** `ChatRule` is unchanged, because a long name already in
  a config must never stop it loading. The cap applies in three places:
  - `set_chat_permission` raises `LineError("invalid_setting")` for a name longer than 100
    characters;
  - the GUI's add-chat path refuses it with a message;
  - "Pick from LINE" skips such names.
- **Turning redaction off asks for confirmation** in the GUI (yes/no dialog, EN + zh-TW).
  Turning it on, and Restore defaults, need none. The GUI audit stays as it is.
- Drop the plan's `widening_changes` claim: the real guard is `UPDATABLE_KEYS`. Add a test
  that `update_settings({"redact_messages": false})` is refused.
- `model.reset` already gives `redact_messages=True`; only the reset text mentions it.
