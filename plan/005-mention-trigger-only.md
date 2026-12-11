# 005: refuse only `@` that opens LINE's mention suggestions

## Finding (live, 2026-12-11, test group with 2 members, zh-TW UI)
Typed by hand into the group's input (not sent): the mention suggestion list opens for `@`
at the start of the input and after a space, and NOT after a CJK character (`你好@`), a
full-width bracket (`（@`) or an ASCII letter (`a@`).

## Change
- `policy.mention_trigger(final) -> bool`: true if some `@` / `＠` is at index 0 or follows
  a space (category `Zs`), skipping zero-width marks (`Mn`, `Me`, `Cf`) in between.
  `final_text` already refuses control characters and line/paragraph separators. Everything
  else is allowed (email `a@b.example`, `你好@x`, `（@x`, `(@x`, `]@x`).
- Review: the hand test covered only a few spots and never pressed Return with the list
  open. So the group smoke sends a real message with `@` after a letter, CJK, `(`, `,`, `]`
  and full-width `＠`, with `--at` set to the start of a member's name (the list would have a
  match if it opened), and requires `status: "sent"` (last message equals the text), not
  `unconfirmed`.
- `require_no_mention` and the second guard in `LineUi.send` both call it (one rule).
- `final` includes `message_prefix`, so a prefix ending in a space makes a leading `@` in the
  text a trigger: correct, the rule runs on what is typed.
- Safety net, partial: if LINE opens suggestions anyway and Return leaves text in the input,
  `input_changed` / `send_failed` fires. If Return picked an entry and sent, the result is
  `unconfirmed` (the last message differs), not `sent`. Re-check on a LINE update or in
  another UI language (noted in the code).
- `mention_text` message, `SEND_DESCRIPTION`, README, CHANGELOG (1.0.0 is not released yet:
  edit its entry), ROADMAP item 1 updated.
- `scripts/smoke.py --group --send`: the real group message carries an email-like `@` and a
  CJK-adjacent `@`; add a dry-run refusal for ` @x`.

## Tests
`tests/test_groups.py`: refused (`@x`, `hi @x`, `hi　@x`, `hi @x`, `＠x`, `hi ＠x`,
prefix `"[bot] "` + `@x`); allowed and sent (`a@b.example`, `你好@x`, `（@x`, `hi＠x`).
`tests/test_server.py`: dry run allows `a@b.example` in a group, refuses `hi @Mom`.
Live: `scripts/smoke.py --chat <group> --group --send`.
