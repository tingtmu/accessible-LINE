# 034: An agent's own Read grant waits for the Review

## Context
`set_chat_permission(name, read=True)` takes effect at once. The Review only blocks sends (plan/030 noted it).
So an agent misled by a message can add any 1:1 chat whose exact name it knows and read it before the user
sees anything. That breaks "the agent can only see chats you allow".

## Decision
A Read permission the agent granted is not usable until the user approves it. Only that chat is held back:
chats the user allowed stay readable, so an agent cannot lock the user's other chats by asking for one more.

- No new config field (mixed versions): the state is already in `agent_changes_to_review`, as
  `<ISO time> agent (<tool>): chats[<name>] read granted`. `policy.read_pending(settings, name)` is true when an
  entry's change is exactly that text for that name. Equality, not a search: a name cannot imitate another's entry.
- `policy.may_read(settings, rule)`: `rule.read` and not pending. The one rule for every read path:
  - `require_read` raises the new code `read_pending_review` (so `read_messages`, `search_messages`,
    `view_attachment`, `watch_chat`);
  - `list_allowed_chats` leaves the chat out (its preview is message text);
  - the Watcher cancels a watch whose chat is pending, as for a lost Read permission.
- Approving: *Approve all* in the settings app, or deleting the entries in `config.json`, as before. New: when the
  user turns Read on for a chat in the settings app, that chat's own `read granted` entries are dropped
  (`model.build`), else the user's tick would show but not work. Its send entries and all others stay.
- The tray notifies on every rise of the count, not only from 0: the agent may now be waiting to read.
- Turning Read off and on again by the agent is a new grant, so it waits too.
- The tool result, tool texts, review hint (EN, zh-TW), READMEs, AGENT-SETUP and GLOSSARY say it.

## Not done
- Holding back the other widening settings: each one only matters with a send (blocked) or with a readable chat.
- Servers and trays up to 2.11.0 that still run ignore this until restarted.
- Read grants already waiting at the update are held back too: intended, in the CHANGELOG.
- An agent that can edit `config.json` or drive the screen can still approve itself (README, unchanged).

## Tests
- Self-grant: read, search, view, watch refused with `read_pending_review`; the chat is absent from
  `list_allowed_chats`; other chats still readable; readable after the entries are cleared.
- Off and on again: pending. Send-only grant: does not hold back an existing Read permission.
- Names that contain another chat's entry text do not hold it back.
- Watcher: a pending chat's watch is cancelled and never polled.

## Results (2026-12-30)
Unit tests and `scripts/smoke.py` (live, Keep Memo) pass; smoke now adds a chat as the agent and expects
`read_pending_review`. Diff review: no way around the gate found. Left: if the user settles one entry and the agent
adds another within one tray poll (2 s), there is no new toast; the badge and the window show it.
