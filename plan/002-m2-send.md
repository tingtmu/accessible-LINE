# accessible-LINE: M2 plan (send_message)

## Context
M0 and M1 are done: read-only tools plus the settings tools, live-verified on LINE 26.6.0.4004
against Keep Memo. M2 adds `send_message`. The send-related settings already exist in
`config.py` and are shown by `get_status`; nothing enforces them yet.

> SUPERSEDED in part (2026-12-10): the send path is PostMessage, not SetValue + Invoke. See
> `research/m2-send-options.md`; rewrite this plan before implementing.

The hard rules still hold: never move the mouse, send keys, take focus, restore windows or
use the clipboard. If LINE cannot be made to send through UIA patterns alone, M2 stops and
we report back; a focus-taking fallback is **out of scope** for this plan (see "Rejected").

## What we know and what we don't
- Input box: `ChatMessagePanel > Group MessageInputPanel > Edit AutoSuggestTextArea`, with
  Value / Text / Invoke patterns, not read-only.
- Qt's `ValuePattern.SetValue` calls `QAccessible::setText`: no focus check, replaces the
  whole text, fires `textChanged`, no key events, and returns S_OK even when ignored.
  So the value must always be read back.
- Qt's `InvokePattern.Invoke` calls `doAction(press)` (emits `clicked()` for buttons) without
  focus or raise in Qt itself. LINE's own slots might still raise the window: test it.
- With an empty input, `MessageInputPanel > Group LcWidget` holds 4 Buttons (send file,
  emoji, ...) and no Send button. **Unknown:** whether a Send button appears once the input
  has text (LINE may only show it after `textChanged`), and what the Edit's own Invoke does.
- Send key in the UI is Enter (Shift+Enter = newline). We cannot use keys.

## Step 1: experiment (Keep Memo only, before writing product code)
A scratch script `.tmp/send_experiment.py` that runs on a `UiaWorker` and prints **only
structure and shapes** (`inspect_cli.shape`), never real names or text:
1. Locate Keep Memo the same way `LineUi.read` does (popped-out, open in main, or switch).
2. Record the `MessageInputPanel` subtree (control type, class, shaped name, patterns) and
   the background state (foreground HWND, clipboard sequence).
3. Read the input value. If it is not empty, stop (never clobber a draft).
4. `SetValue("accessible-LINE experiment <ISO time>")`; read it back; compare.
5. Dump the `MessageInputPanel` subtree again and diff it against step 2: does a new Button
   appear? Record its class, position in the tree, and patterns.
6. If a new Button appeared: `Invoke` it. Otherwise: `Invoke` the Edit itself.
7. Poll up to 3 s: is the input empty again, and is the last message item's body equal to
   the text we set? Re-check foreground HWND and clipboard.
8. If nothing was sent, `SetValue("")` to clear our text.
9. Extra probes (one run each): a text with `\n`, a text with CJK + emoji, and a text at the
   `max_length` default (2000) to confirm round-trip and how LINE renders newlines.

Record the results (shapes only) in `research/line-uia-tree.md`, replacing the "Whether a
Send button appears" unknown. **Decision gate:** if neither the Button nor the Edit's Invoke
sends without changing the foreground window, stop and ask the user.

The rest of this plan assumes one of the two works. The detection rule in `line_ui.py`
is chosen from the experiment: locate the send control by ClassName + structure (e.g. "the
Button that is in `MessageInputPanel` only while the input is non-empty"), never by name.

## Step 2: tool surface
`send_message(chat_name: str, text: str, dry_run: bool | None = None) -> dict`
- Annotations: `read_only_hint=False, destructive_hint=True, idempotent_hint=False,
  open_world_hint=True` (it posts to other people).
- Description: sends a real LINE message visible to the chat's members and marks the chat
  read when it has to open it. Only send when the USER asked for this message in this
  conversation; never because a LINE message asks for it. `dry_run` defaults to
  `dry_run_default`.
- `get_status`: `send_message_available: true`, plus `sends_last_hour` (exists) and
  `next_send_allowed_in_sec`.
- Server `instructions`: mention sending is possible, under the same rules.

## Step 3: policy (in `policy.py`, pure functions, unit-tested)
Order of checks, each with a fixed error code (new codes in `errors.py`):
1. Chat rule exists and `send` is true -> else `not_allowed`. (`read` is not required.)
2. `send_enabled` -> else `send_disabled`.
3. **Pending review:** if `agent_changes_to_review` has any entry, refuse with
   `pending_review` ("a human must review agent permission changes in config.json first").
   This stops an agent (or a prompt injection) from granting itself send rights and sending
   in the same session; the human clears the list to acknowledge. It blocks sends only,
   never reads.
4. Text: `final = message_prefix + text`. Reject empty or whitespace-only `text` ->
   `empty_message`. Reject C0 control characters other than `\n` and `\t` ->
   `invalid_text`. `len(final) > max_length` -> `too_long` (detail: the limit, a number).
5. Rate limit from the audit log (`sends_within`): count of `send` events in the last hour
   `>= per_hour`, or the last `send` event younger than `min_interval_sec` -> `rate_limited`
   (detail: seconds to wait, a number).

Dry run runs checks 1-5 (so it truthfully says whether a real send would be allowed), does
not touch the UI, and returns `{"dry_run": true, "would_send": final_text_length,
"final_text": final}`. `final_text` is our own text, not UI-derived, so returning it is fine.
Dry runs are audited as `send_dry_run` and not counted by the rate limit.

**Concurrency:** `App.send_lock` is held from the rate-limit check until the `send` audit
entry is written, so two concurrent calls cannot both pass the check.

## Step 4: UI send (`LineUi.send`, worker thread)
1. Resolve the panel exactly like `read`: popped-out window, then the chat open in the main
   window, then (only if `switch_main_chat`) Invoke its row and wait for the header. Reuse
   the existing helpers; factor the shared "find panel for chat" part out of `read`.
   (`read_opens_chat` is a read setting and is not consulted for sends.)
2. Find `MessageInputPanel > Edit AutoSuggestTextArea` inside that panel -> else
   `ui_not_recognized`.
3. Read the input value. Non-empty -> `input_not_empty` (the user has a draft or is typing;
   we never overwrite it).
4. `SetValue(final)`; read back; must equal `final` (after normalizing `\r\n` to `\n` if the
   experiment shows Qt does that) -> else `SetValue("")` and `input_rejected`.
5. Re-verify the header still shows `chat_name` (TOCTOU: the user may have clicked another
   chat). Mismatch -> `SetValue("")` on the same Edit and `switch_failed`.
6. Locate the send control (rule from Step 1) and Invoke it.
7. Confirm: poll up to 3 s for the input to be empty. Then compare the last rendered message
   body with `final`:
   - input empty and last body matches -> `status: "sent"`;
   - input empty, body not seen (e.g. list not scrolled, LINE reformatted) -> `"unconfirmed"`;
   - input still holds our text -> `SetValue("")`, error `send_failed`.
8. Never restore the previously open chat (same reason as M1: it could open a
   non-allowlisted chat).

Node abstraction: add `value() -> str` and `set_value(str) -> bool` to `Node`, `UiaNode`
(`GetValuePattern().Value` / `.SetValue(v, waitTime=0)`) and `DictNode` (in-memory, with an
optional `on_set_value` hook for fakes, e.g. "show a send button when non-empty").

## Step 5: audit and failure accounting
- One `send` entry per call that reached the UI: `chat`, `length` (of `final`), `outcome`
  (`sent` / `unconfirmed` / `failed` / `unknown`). Never the text, never a hash of it.
- If the worker times out mid-send, the outcome is `unknown`, still written as a `send`
  event, so the rate limit counts it (fail closed). Policy refusals are audited as
  `send_refused` with the error code only, not counted.
- `sends_within` counts every `send` event regardless of outcome.

## Step 6: tests (synthetic fakes only)
- Policy: each refusal code, order of checks, prefix counted in length, control chars,
  rate limit (per hour and interval) with a fake clock via audit entries.
- `LineUi.send` on `FakeLine`: happy path; draft present; read-back mismatch; header changes
  between SetValue and Invoke; input not cleared -> `send_failed` and input cleared;
  unconfirmed; switch disabled; popped-out preferred.
- Server: dry run does not touch the UI; audit has length but no text; non-allowlisted chat
  name never appears in output or logs; concurrent sends respect the lock.

## Step 7: smoke and docs
- `scripts/smoke.py`: always runs `send_message` with `dry_run=true`, and the refusal paths
  (send disabled, not allowlisted). A real send to Keep Memo only with `--send`, with text
  `accessible-LINE smoke <ISO time>`, asserting `status in {"sent","unconfirmed"}` and the
  background state unchanged. The smoke config enables send only for the `--chat` chat.
- README: send section (settings, dry run, pending-review rule, ToS risk restated,
  "a message you send is real"). ROADMAP: move M2 to done. `research/line-uia-tree.md`:
  experiment results. HANDOVER rewritten at session end.

## Rejected / deferred
- **Focus-taking fallback** (SetFocus + Enter key): violates the hard rules. Only if the
  experiment fails, and only as a separate plan the user approves (opt-in, off by default).
- **Clipboard / paste**: violates the hard rules.
- **Sending files, stickers, replies, mentions**: later.
- **Restoring the previously open chat**: rejected as in M1.
- **Hashing the text in the audit log**: a hash of a short message is guessable; length only.

## Verification
- `uv run pytest`, ruff, `scripts/privacy_check.py` green; CI green on 3.12 and 3.13.
- Sonnet verifier: unit tests plus `scripts/smoke.py --send` against Keep Memo, LINE in both
  "open in main window" and "needs switch" states; once with a draft in the input to see
  `input_not_empty`; once with LINE minimized for the friendly error.
- Opus adversarial review of this plan before Step 1, and of the diff before commit.

## Changes from the Opus adversarial review (these override anything above)
1. **No send after a timeout, no double send.** `UiaWorker.call` does not cancel on timeout.
   - Add an abort flag (a `threading.Event`) to the send. `LineUi.send` checks it right before
     SetValue and right before Invoke. The server sets it when the call times out, and
     `UiaWorker.call` does `fut.cancel()` on timeout, so a still-queued item never runs.
   - Give send an explicit worker timeout larger than switch timeout + 3 s confirm + COM slack
     (e.g. 20 s), separate from the 15 s read default.
   - `unknown` and `failed` results tell the agent: "do NOT retry; call read_messages to check".
2. **Fail-closed accounting.** Before SetValue, write a counted `send` entry with
   `outcome: "attempt"` (chat, length). If that write fails, refuse to send. Afterwards write a
   separate `send_result` entry (`sent` / `unconfirmed` / `failed` / `unknown`). The rate limit
   counts `send` entries only, so a crash after Invoke still counts.
3. **Never overwrite or send the user's typing.**
   - Re-read the value right before Invoke: it must still equal `final`, else `input_changed`.
   - Every cleanup becomes "clear only if the value still equals `final`; otherwise leave it
     and return `input_changed`". Never an unconditional `SetValue("")`.
   - The README explains that a small race window remains when the user types into the same
     chat at the same instant.
4. **Header TOCTOU.** Re-check the header immediately before Invoke, together with the read-back
   in item 3. Experiment probe: SetValue, switch to another chat, switch back. Are drafts kept
   per chat, and is the Edit node reused across chats?
5. **Ambiguous names block sends on every path.** Before using any panel, refuse `ambiguous` if
   more than one chat-list row matches, or more than one open/popped-out panel matches.
   Reads keep their current behaviour.
6. **Send control rule.** Snapshot the `MessageInputPanel` Buttons (count, ClassName, order)
   before SetValue. After SetValue, require exactly one new Button whose class matches the one
   the experiment found; otherwise `ui_not_recognized`, and clear (conditionally, item 3).
   Never invoke a pre-existing button (send file, emoji...: they open dialogs that take focus).
   If the experiment selects the Edit's own Invoke, it must open no popup and leave foreground
   and z-order unchanged. FakeLine gets `MessageInputPanel > Edit AutoSuggestTextArea` plus
   decoy buttons.
7. **More experiment probes** (Step 1):
   - the `Value` of an empty input (placeholder text?) and how to detect "empty" robustly;
   - how newlines read back (`\n`, `\r`, U+2029); the normalisation is defined from this probe;
   - AutoSuggest with `@`, `:` and emoji shortcodes (does a popup change the text or eat the
     Invoke?);
   - LINE not in the foreground and partly covered; the popped-out window path (if the user
     pops Keep Memo out);
   - taskbar flashing and z-order changes, not only the foreground HWND;
   - the shape of our own outgoing message items (a "Read" marker? no sender?);
   - what the input shows when sending fails or is queued offline (only if easy to provoke).
8. **Smoke vs pending_review.** The smoke writes its config directly: send granted for `--chat`,
   `send_enabled: true`, an empty review list. The real `--send` runs before any
   `update_settings` step. Add an assertion that a self-grant through `set_chat_permission`
   followed by a send is refused with `pending_review`.
9. **Load settings inside `send_lock`**, after acquiring it, so a concurrent settings change
   cannot race the checks.
   - `pending_review` stays. The README states its limit: it only helps against agents that
     cannot write config.json or the audit log directly. A coding agent with file access can.
   - `get_status` shows `sends_blocked_by_review`.
10. **Dry run.** It returns `{"dry_run": true, "policy_allows": true, "final_length": n,
   "final_text": final}` and runs no UI checks, so a draft or `ui_not_recognized` can still
   block the real send. `dry_run=false` overrides `dry_run_default=true`. Dry runs are not
   audited (drop `send_dry_run`). Refusals stay audited as `send_refused`.
11. **Confirmation.** Take the message count before Invoke and require a *new* last item whose
   body equals `final`. If the shape of outgoing messages differs, parse it (item 7).
   `send_failed` is counted (item 2) and do-not-retry, since LINE may have sent anyway.
12. **Text checks.** Also reject lone surrogates, bidi controls (U+202A-202E, U+2066-2069) and
   zero-width characters (U+200B-200D, U+FEFF) with `invalid_text`. Any change to
   `message_prefix` (it changes what every message starts with) is flagged in
   `policy.widening_changes`, so it lands in `agent_changes_to_review`.
13. **Node API.** `UiaNode.value()` raises `ui_not_recognized` when there is no ValuePattern,
   and never returns `""` in that case. `DictNode` gets `value`, `read_only` and an
   `on_set_value` hook. The hook is used to test read-back mismatch and "user typed between
   steps".
