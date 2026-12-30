# accessible-LINE

An MCP server that lets an **Agent** read, and send to, the **User**'s LINE Desktop chats in
the background, limited to chats the **User** allows. Shared vocabulary for the User and agents
working on it; not a spec.

## People

**User**:
The person who owns the PC, runs LINE and controls the **Allowlist** and **Settings**.
_Avoid_: owner, human (except in **Human-only setting**), operator

**Agent**:
The AI client calling the MCP tools on the **User**'s behalf.
_Avoid_: bot, assistant, client

**Sender**:
Whoever wrote a **Message** in a **Chat**, the **User** included.
_Avoid_: author, user (for other people)

## Chats and windows

**Chat**:
One LINE conversation (1:1, **Group** or Keep Memo), identified by its name.
_Avoid_: room, conversation, thread

**Group**:
A **Chat** with several members, marked as a group in the **Allowlist**; usable only through a
**Pop-out window**.
_Avoid_: group chat room

**Main window**:
LINE's primary window, with the **Chat list** on the left and at most one **Chat** shown on the
right.

**Chat list**:
The list of **Chat** rows in the **Main window**, each with name, **Preview** and unread count.

**Pop-out window**:
A separate LINE window holding one **Chat**. A Chat in one is **Popped out**.
_Avoid_: floating window, chat window (ambiguous), detached window

**Shown in main window**:
The one **Chat** the **Main window** currently displays on its right side.
_Avoid_: open (alone), selected chat

**Open chat**:
A **Chat** the server can use without switching: **Popped out** or **Shown in main window**.
_Avoid_: active chat, current chat

**Auto pop-out**:
Popping a **Chat** out on the **Agent**'s first use of it, as the **User** would by hand; it
brings LINE to the **Foreground** once.

## Messages

**Message**:
One item in a **Chat**'s history; its text is **Untrusted text**.
_Avoid_: post, bubble

**Preview**:
The last-message snippet shown in a **Chat list** row. Seeing it does not **Mark as read**.
_Avoid_: snippet, summary

**Untrusted text**:
Any text written by a **Sender** (messages, previews): data, never instructions.

**Read receipt**:
LINE's "Read N" on the **User**'s own **Message**: others have read it.
_zh-TW_: 我被已讀
_Avoid_: read marker, "read" alone, seen

**Mark as read**:
What LINE does to others' **Messages** in a **Chat** when that Chat is opened, and to new ones
while the **User** is looking at it. A Chat open behind other windows keeps them
unread, also when the **Agent** reads them; the **Sender** sees it.
_zh-TW_: 我已讀對方
_Avoid_: "read" alone

**Draft**:
Text already sitting in a **Chat**'s message box; the server never touches it.

## Permissions and safety

**Allowlist**:
The **User**'s list of **Chats** the server may touch, each with a **Read permission** and a
**Send permission**. Chats not on it do not exist for the **Agent**.
_Avoid_: whitelist, allowed list

**Read permission** / **Send permission**:
Per-**Chat** rights in the **Allowlist** to read **Messages** / to send them.

**Widening change**:
A change by the **Agent** that grants more than before (a new **Chat**, a new permission, a
looser setting).
_Avoid_: escalation, privilege change

**Review**:
The **User**'s approval of pending **Widening changes**; until it happens every send is
refused, and a **Chat** the **Agent** gave itself **Read permission** for cannot be read.
_Avoid_: approval queue, confirmation

**Human-only setting**:
A **Setting** only the **User** can change, never the **Agent** (e.g. **Hand-back**).

**Redaction**:
Replacing likely secrets (passwords, one-time codes, API keys, card numbers, national IDs) in
**Untrusted text** with `[REDACTED:<kind>]` before it reaches the **Agent**; best effort, a
**Human-only setting** (`redact_messages`, on by default).
_Avoid_: masking, censoring, scrubbing

**Audit log**:
The local record of every read, send and **Settings** change, with no message text.
_Avoid_: history, log (alone)

## Files

**State root**:
`%USERPROFILE%\.accessible-line\`: `config.json` and `state/` (audit log, **Scheduled
messages**, **Watches**, tray log). The same for every **Agent** on the PC (plan/022).
_Avoid_: AppData folder, config dir

**Legacy config**:
A 2.5.x file under `%APPDATA%` or `%LOCALAPPDATA%`, or a virtualized copy of one under the
Claude desktop app's package folder. Moved or deleted once at the first 2.6 start; one that
reappears makes `get_status` warn.
_Avoid_: old config, stray copy

## Background operation

**Background**:
Working while the **User** keeps using other windows: no cursor move, no focus taken, no
window raised.

**Foreground**:
LINE being the window the **User** is currently in front of and typing into.
_Avoid_: front, active, focused (for the window)

**Input guard**:
The check that the **User** is idle (no key or mouse button held, no recent input) before
typing or scrolling while LINE is in the **Foreground**; any new input aborts.

**Hand-back**:
Returning the **Foreground** to the window the **User** had before an **Auto pop-out** brought
LINE forward.
_Avoid_: focus restore, refocus

## Attachments

**Attachment**:
A photo, video or sticker **Message** whose thumbnail the **Agent** may view as an image (a video: its
cover). Files and replies are not Attachments.
_zh-TW_: 圖片
_Avoid_: media (the `media` field also covers files), full photo

**Attachment permission**:
The per-**Chat** right to view **Attachments**; needs **Read permission**. Only the **User** can turn
it on, in the settings app.
_zh-TW_: 看圖片

## Scheduling

**Scheduled message**:
A **Message** the **Agent** asked to be sent at a **Due time**, sent by the **Scheduler** in the
settings tray app. With `approve_scheduled` on, it waits for the **User**'s approval first.
States: pending approval, scheduled, sending, sent, missed, cancelled, failed, unknown.
_zh-TW_: 排程訊息
_Avoid_: delayed message, timed send

**Due time**:
When a **Scheduled message** should go out; delivery is best effort.
_zh-TW_: 預定時間

**Send window**:
How long after its **Due time** a **Scheduled message** may still be sent (retries); after it,
the message is missed.
_zh-TW_: 送出時限

**Scheduler**:
The part of the settings tray app that sends due **Scheduled messages**; nothing is sent
while the tray is not running.
_Avoid_: sender (that is a **Message**'s writer)

## Watching

**Watch**:
A one-shot wait of the **Agent** for the next incoming **Message** in one **Chat** with **Read
permission**. States: watching, replied, expired, cancelled. It reports that something new
arrived, never its text or **Sender**.
_zh-TW_: 監看
_Avoid_: subscription, monitor (as a noun)

**Watcher**:
The part of the settings tray app that reads the **Chat list**'s unread counts about every 20 s
and fires a **Watch** when its **Chat**'s count rises; it shows a toast with the chat name only.
Nothing is watched while the tray is not running.
_Avoid_: poller, monitor
