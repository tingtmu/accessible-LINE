# 035: The time of a reply

## Context
`read_messages` gave some replies no `time`, and left the time in their text. Live rows (masked probe
`.tmp/t034/replies.py`, Keep Memo, English UI, 2026-12-30; synthetic example):
`A reply to Bob's message. Bob's original message: hi. Reply: ., 7:35 PM, `

An own message LINE marks as read ends `<time>, Read`. This row has the same `, ` with nothing after it: an
empty read marker (inferred). A reply that has the marker (`…, 7:35 PM, Read 1`) was already parsed.

## Decision
- The message suffix also accepts `<time>, ` with nothing after it. `read` stays absent. The rule names no
  words, so it does not depend on the UI language.
- A body cannot imitate it: LINE puts the real time after every body, so a typed "7:35 PM, " is never at the end.
- Such a row is never an Attachment, in any language (`Message.bare`). Until now the missing time ensured that;
  the English wording alone (`_REPLY`) would not cover the zh-TW UI.

## Not done
- Separate fields for sender, quoted message or reply (the user's decision, 2026-12-30): LINE gives plain text
  that message bodies can imitate, and the agent can read the wording itself.

## Live results (2026-12-30, English UI, masked)
Five replies in two groups, all with their time: own text and sticker replies end `<time>, Read N`, someone else's
text replies end `<time>` (`A reply from <X> to <Y>'s message. …`). LINE does not offer a photo as a reply. So only an own
reply nobody has read yet ends with the empty marker.

## zh-TW UI (2026-12-30, LINE 26.7.0.4043, masked)
Seventeen replies in three chats, all with their time: `[<X>]回覆<Y>的訊息。<Y>的原始訊息：<text>。回覆內容：<text>。, 下午 7:35`,
then `, 已讀 N` (own, read), `, ` (own, unread) or nothing (someone else's). The label 內容 was checked in the two test
chats, where all three rows had it.
- `_REPLY` now knows this wording too, so such a row is never an Attachment, also with a filled read marker. The name
  must appear twice (a back-reference), and is at most 100 characters, which also bounds the search.
- `scripts/smoke.py` passes on 26.7 in Keep Memo and the test group (read, scroll, dates, search, view, pop-out), and one real
  send to the group: `compat.TESTED_SERIES` has 26.7. Watch (a real reply) and the scheduler (approval waits; a real send) pass too.
