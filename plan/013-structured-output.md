# plan/013 — Structured MCP output (typed tool results)

## Context
ROADMAP "Next (2.x)": *Structured MCP output: typed return models so clients get
`structuredContent`.* Today every tool returns a bare `dict`; MCP SDK 2.3.0 treats a bare `dict`
annotation as unstructured (`func_metadata._create_output_model`: `get_type_hints(dict)` is empty),
so clients get only a JSON text block and no `outputSchema`. Shapes are assembled ad hoc from dict
literals in `line_ui.py`, `sending.py`, `compat.py` and `server.py`, merged with `{**a, ...}`, so a
key can drift or vanish without any check.

Outcome: every tool publishes an `outputSchema` and returns `structuredContent` (plus the same JSON
as text, as the spec asks), from one typed contract that the producers build directly
(end-to-end models, chosen by the user). The models are reusable by later features (new-message
notifications, finding chats) and give pyright (roadmap) something to check.

Facts this plan relies on (SDK source read in `.venv`, research by subagent):
- SDK: a `BaseModel` return annotation → `output_schema` = the model's JSON schema (root `$ref`
  inlined; nested models stay in `$defs`); `convert_result` returns `content` =
  `pydantic_core.to_json(result, indent=2)` (same text form as today) and `structured_content` =
  `model_dump(mode="json", by_alias=True)`. A returned instance of the exact model is not
  revalidated. `ToolError` still yields `isError` with no `structuredContent`.
- SDK client (`mcp.Client`) validates `structuredContent` against `outputSchema` with `jsonschema`
  (already installed via `mcp`) and can connect to an `MCPServer` in-process.
- Spec (2025-06-18 … 2026-07-28): servers MUST return conforming structured results; SHOULD also
  return the JSON as text. Clients: Claude Code/Desktop forward `structuredContent` to the model
  (they may prefer it over text); Cursor forwards only text. Known client breakages come from
  root schemas without `type: object`, a draft-07 `$schema`, or results that fail the schema;
  none found for local `#/$defs` refs. `outputSchema` is not sent to the model by Claude Code
  (no tool-listing token cost there).

## Design

### 1. `src/accessible_line/results.py` (new, ~200 lines): the output contract
- Base `Result(BaseModel)`: `ConfigDict(frozen=True, extra="forbid")` and a `mode="wrap"`
  `model_serializer` that drops `None` values **only when `info.mode_is_json()`** (Python-mode
  `model_dump()` keeps them, so internal copies and tests are unaffected; verified by the
  reviewer through `Client`). Rule: every nullable field defaults to `None` (never required),
  so dropping keeps results schema-valid; `None` means unknown / not applicable. Effects: the
  text and `structuredContent` stop emitting `"read": null`, `"warning": null`, … (fewer
  tokens, notably per message in `read_messages`). Field declaration order = wire key order.
- `pydantic>=2.11,<3` becomes a declared dependency (imported directly since 1.0, only pulled
  in through `mcp` today).
- Models (names follow GLOSSARY terms):
  - `Message`: `untrusted_text`, `time`, `date`, `read` (`str|None`/`bool|None`).
  - `MessagesRead`: `chat_name` (first, as today), `source: Source` (Literal of the four
    `_locate` sources), `count`, `messages: list[Message]`, `scrolled=False`,
    `reached_top=False`. `line_ui.read` knows the name, so it fills `chat_name`.
  - `ChatPermissions`: `read`, `send`, `group`.
  - `ChatState` (from `line_ui`): `name`, `popped_out`, `open_in_main`, `list_status:
    Literal["visible","ambiguous","not_visible"]`, `unread` (absent: no badge / unknown),
    `untrusted_preview`.
  - `AllowedChat(ChatState)`: `permissions: ChatPermissions` (required), built by the server
    (today it mutates `c["permissions"]`, which frozen models forbid).
  - `LineState` (flat, all optional, no root `anyOf`): `running`, `state` (error code when not
    running), `main_window: Literal["ok","hidden","minimized","unrecognized"]`,
    `popped_out_chat_windows`, `version`, `support: Literal["supported","untested","unknown"]`,
    `tested_series`, `warning`, `error`.
  - `VersionSupport` (returned by `compat.assess`, merged into `LineState`).
  - `SendResult`: `chat_name`, `dry_run`, `status: Literal["sent","unconfirmed"]|None`,
    `source|None`, `length`, `final_text|None`, `policy_allows|None`.
  - `ReadyToSend`: `ready`, `blockers: list[str]`, `will_pop_out=False`.
  - `ConfigChange`: `ts`, `actor|None`, `tool|None`.
  - `DiffEntry`: `before: Any = None`, `after: Any = None` — a plain `BaseModel`, NOT a
    `Result`: `null` stays meaningful (chat added / removed, as in the audit log).
  - Tool results:
    - `StatusResult`: `server_version`, `config_path`, `audit_log_path`,
      `send_message_available`, `local_time`, `utc_offset`, then the settings section
      (optional: absent on the `settings_error` path) `settings: Settings|None`,
      `sends_blocked_by_review|None`, `next_send_allowed_in_sec|None`, `settings_error|None`,
      then `last_config_change: ConfigChange|None`, `sends_last_hour`, `line: LineState`,
      `ready_to_send: dict[str, ReadyToSend]|None`.
    - `ChatListResult` (`chats: list[AllowedChat]`, `note`).
    - `ReadMessagesResult(MessagesRead)` + `note`.
    - `ScheduledView` (`text`/`length` only while waiting), built by the server's
      `_entry_view` (results.py imports only pydantic and `config.Settings`; `state: str`,
      the states are documented in the tool description).
    - `ScheduleCreated(ScheduledView)` + `send_at_utc`, `warnings: list[Literal[...]]`,
      `local_time`, `utc_offset`; `ScheduledList` (`scheduled`, `local_time`, `utc_offset`);
      `CancelResult` (`id`, `state`).
    - `SettingsChange`: `warning|None` FIRST (as today), `changed`,
      `diff: dict[str, DiffEntry]|None`, `settings: Settings`.
  - `local_time`/`utc_offset` are declared on the three models that carry them (no mixin).
- `Settings` (config.py) is reused as is inside results: one source of truth for settings.
- Error codes stay plain `str` (not a Literal of `errors.MESSAGES`): adding a code must not change
  every schema.

### 2. Producers build models (no more MCP-bound dict literals)
- `line_ui.py`: `status() -> LineState`, `list_chats() -> list[ChatState]`,
  `read()`/`_read_stable`/`_read_older`/`_messages -> MessagesRead` (`{**r, "scrolled": …}` →
  `r.model_copy(update=…)` with field names only: `model_copy` neither validates nor rejects
  unknown keys; `_read_stable`'s `current == previous` works on frozen models), `_confirm`
  returns a `(status, source)` tuple. `parsing.Message` stays internal; `_messages` maps it to
  `results.Message`. `pickable_chats` (GUI only, never MCP) stays a dict: out of scope.
- `compat.assess -> VersionSupport`. `sending.send -> SendResult` (dry run now reports `length`,
  not `final_length`). The result of a real send is built after Return was pressed: build it
  from already-checked values, and if building it ever fails, map that to `send_unknown`
  (type logged only), never `internal_error` (which lacks "do NOT retry" and would make the
  Scheduler mark a sent message wrongly). `gui/scheduler.py` ignores the return value
  (verified).
- `audit.py` stays generic (dicts). The server builds `ConfigChange` from
  `last_config_change()` inside its own try (audit.jsonl is user-editable): a bad entry omits
  the field (type logged), keeping "each status section degrades on its own".

### 3. `server.py`: annotate, do not reshape
- Every tool returns its `results` model (`-> StatusResult`, …); `_ready_to_send ->
  dict[str, ReadyToSend]`; `_entry_view -> ScheduledView`; `_save_change ->
  SettingsChange`.
- All model construction stays inside `guarded`: a `ValidationError` (its message holds
  `input_value`, i.e. UI text) becomes `internal_error` with the type only.
- `guarded(out, fn)` also checks `type(result) is out` and raises `internal_error` otherwise.
  Reason (reproduced by the reviewer): if a tool returned anything else (a leftover dict), the
  SDK would validate it in `convert_result`, outside `guarded`, and on failure log the full
  traceback with `input_value` (`mcpserver/server.py:455`). A test checks each tool's `out`
  equals its return annotation.
- Check `worker.py` and `gui/scheduler.py` log exception types only (they do today; keep it).
- `get_status`: `settings` becomes the full `Settings` (as `update_settings` already returns), so
  the separate `allowlist` and top-level `agent_changes_to_review` keys go (now
  `settings.chats` / `settings.agent_changes_to_review`). This avoids a second, hand-kept
  settings model. Tool description ("the chat allowlist" → `settings.chats`) and the README
  tool row updated.
- Tool descriptions: one sentence where keys can be absent ("fields are omitted when unknown").
- No `structuredContent` on errors (spec does not ask; `ToolError` path unchanged). Structured
  error payloads are a non-goal.

### Agent-visible changes (CHANGELOG, minor release 2.3.0)
Added: `outputSchema` + `structuredContent` on all 9 tools. Changed: `null` fields are omitted
(except in settings diffs);
`get_status.settings` holds the allowlist and review list (`allowlist` key removed); dry-run
`send_message` reports `length` (was `final_length`). Everything else keeps its keys.

## Files
- New: `src/accessible_line/results.py`, `tests/test_results.py`,
  `research/mcp-structured-output.md` (spec + client findings above, with sources).
- Change: `line_ui.py`, `compat.py`, `sending.py`, `server.py`, `pyproject.toml` (+ `uv.lock`);
  tests `test_server.py`, `test_line_ui.py`, `test_send.py`, `test_scroll.py`, `test_popout.py`,
  `test_groups.py`, `test_schedule.py` (`r["x"]` → `r.x`; server tests compare
  `out.model_dump(mode="json")` so they keep asserting the wire shape); `scripts/smoke.py`;
  `README.md` (tool table: structured output), `research/mcp-sdk.md` (drop "typed models are on
  the roadmap"), `CHANGELOG.md`, `ROADMAP.md`, `HANDOVER.md` at session end.

## Tests (`tests/test_results.py`)
Sync tests driving `anyio.run(...)` (no pytest plugin needed). `set_app(...)` before entering
the client (the lifespan calls `get_app()` and closes `_app`); config `"start_tray": false`, so
the lifespan spawns no tray.
1. In-process `mcp.Client(server.mcp)` with the `FakeLine` env: `list_tools` → all 9 tools have
   an `outputSchema` with root `type: "object"`, non-empty `properties`, no `$schema`, every
   `$ref` local (`#/$defs/…`).
2. Same client calls every tool on its success path (incl. dry-run and real send on the fake,
   schedule/list/cancel, update_settings, set_chat_permission): the SDK client validates
   `structuredContent` against the schema; assert `structuredContent == json.loads(text)` and no
   `None` in `Result` fields (`DiffEntry` and `Any` values may hold `null`). One error call:
   `isError`, no `structuredContent`, fixed code text.
3. Contract hygiene over every `Result` subclass: no field both required and nullable; frozen;
   `extra="forbid"`; Python-mode `model_dump()` keeps `None`. Each tool's `guarded` type equals
   its return annotation.
4. Privacy: (a) a producer building a model from invalid UI-derived data inside a tool →
   `internal_error`; (b) a tool forced to return a dict containing a secret → `internal_error`.
   In both, the secret is absent from the client error and from captured logs (caplog, all
   loggers incl. `mcp`).
In-process mode does no JSON framing: `smoke.py` over stdio stays the wire-format proof.
5. Existing suites updated; `test_list_never_leaks_other_chats` still dumps the full result.

## Verification
- `uv run --no-sync ruff check . && uv run --no-sync ruff format --check .`,
  `uv run --no-sync pytest`, `uv run --no-sync python scripts/privacy_check.py`.
- Verifier subagent (Sonnet): unit tests + live `scripts/smoke.py` against Keep Memo (LINE in
  back, user idle). `smoke.py` gains: every tool in `list_tools` has an `outputSchema`, and every
  non-error result has `structured_content` equal to the parsed text (failure otherwise).
- Restart the user's `line` MCP server (currently `CONNECTION_CLOSED`: end stale
  `accessible-line-mcp` by PID) and call `get_status` / `list_allowed_chats` /
  `read_messages` from Claude Code to confirm it accepts the schemas and the model sees the data.
- Opus adversarial review of the diff; fix confirmed findings; then commit.

## Review outcome (Opus, plan stage)
Folded into the design above: `guarded` checks the returned type (the SDK logs `input_value`
when it validates a stray dict outside `guarded`); `None` dropped only in JSON mode (Python
dumps and the serialization schema stay intact); `DiffEntry` keeps `null`; `AllowedChat` instead
of mutating frozen models; full `StatusResult` field list with a degrading `ConfigChange`;
wire key order kept (`warning` first, `chat_name` first); a failure building a real send's
result maps to `send_unknown`. Cuts: `_confirm` returns a tuple, no `from_entry` on the model,
no `LocalTime` mixin.

## Review outcome (Opus, diff stage)
No blockers. Fixed: `ready_to_send.will_pop_out` appeared as `false` on every entry (now only
when true, as before); server tests compare the JSON wire shape again where they compared whole
dicts, and three always-true assertions were replaced; the client conformance test also covers
`get_status` after a change, with a broken config.json and with LINE not running, and a
scrolled read; `get_status` and `list_chats` build their models with keyword arguments (no
dict splats); `_line_state` merges the version through a validated constructor instead of
`model_copy`. Open (pre-existing): a send entry with a bad `ts` in audit.jsonl makes the whole
`get_status` fail (`send_times` / `sends_within` parse every entry).
