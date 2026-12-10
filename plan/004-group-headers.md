# 004: group chat headers and `@` mentions (1.0 items 3 and 1)

## Finding (live, 2026-12-10, LINE 26.6.0.4004, English and zh-TW UI)
A group's header Button is `"<name>, <N person|N people>"` (zh-TW `<name>, N人`), not
`"<name> (N)"`. The chat-list row carries the same token. The popped-out window's UIA root
`Name` is the BARE chat name for a group (`<name>`), while for a 1:1 it equals the header.
With exact-only matching, groups could not be read or sent to at all.

## Rejected first design (found by review)
Trust the header suffix when the chat list has exactly one row for the name with the same
token. Wrong: the list is virtualized, so a scrolled-away real group leaves a contact named
`Family, 4 people` as the only row. Chat-list text cannot tell a group from a contact.

## Design
- `ChatRule.group: bool = False` (config.json, set by the human; `set_chat_permission` keeps
  it; granting it is a widening change; it shows in `diff`).
- `line_ui.shows_chat(root, panel, name, group)`: `group: false` accepts only the exact header
  (the pre-change rule, so existing 1:1 entries cannot start matching a group renamed to their
  name). `group: true` accepts only a popped-out window whose title == name AND whose header
  == `"<name>, <member token>"` (a contact named `Family, 4 people` has that full name as its
  title). Main-window groups are refused (`group_not_popped_out`): its title is "LINE".
- The send TOCTOU re-check and the cleanup use the same `shows_chat` with the job's flag.
- `@` or full-width `＠` in a group send: refused with `mention_text` before anything is
  posted (mention suggestions unverified: the test group has one member and shows none).
  Live verification moves to 1.x. Old-style multi-person "rooms" with a bare header are
  unverified and out of scope.
- No chat-list dependency any more: a popped-out group works with the main window hidden.

- Residual (same as 1:1 entries): chats are identified by name; a second group renamed to the
  allowlisted name would match if it is the popped-out one. Documented in the README.

## Tests
`tests/test_groups.py` (popout read/send, hidden main, 1:1 entry vs group header, group entry
vs exact header, contact named like the suffix with no group row, main-window group refused,
duplicate windows, `@`/`＠`, cleanup path), `tests/test_parsing.py` (tokens, zh-TW shapes),
`tests/test_server.py` (flag kept, flag passed), `tests/test_config_policy.py` (widening).
Live: `scripts/smoke.py --chat <group> --group --send` passed; without `--group` the same
window is refused.
