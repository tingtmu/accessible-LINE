# plan/017 — Docs: README.zh-TW, Codex verification, MCP registry prep

## Context
ROADMAP "Next (2.x)" → **Docs**: `README.zh-TW.md`; verify Codex (the user dropped "at least one
more agent": Codex is the only agent to verify). ROADMAP "Later": MCP registry listing; the user
put the preparation in scope for 2.5.0, but publishing happens only after the 2.5.0 release and
only with the user's OK (the user runs `mcp-publisher login github` themself). No tag, release or
publish in this work. One of three parallel sessions for 2.5.0 (A1 maintenance, A2 redaction
adds one README section, A3 = this plan).

## Scope
### 1. `README.zh-TW.md`
- Full Traditional Chinese translation of `README.md`. Code and config blocks byte-identical;
  tool names, setting keys, error codes and file paths unchanged; LINE UI labels already given
  in both languages keep the zh-TW label. Terms follow `GLOSSARY.md` (`_zh-TW_` entries: 排程訊息,
  預定時間, 送出時限, 我被已讀 / 我已讀對方).
- Language links on line 3 of both files: `English | [繁體中文](README.zh-TW.md)` and
  `[English](README.md) | 繁體中文`. The English link must be absolute
  (`https://github.com/tingtmu/accessible-LINE/blob/main/README.zh-TW.md`) because README.md is the
  PyPI long description, where relative links break.
- If A2's redaction section is on `main` when I rebase, translate it; otherwise say so in the
  report (A2 or a later session translates it).
- Fix stale facts found while translating, in both files: "It is not on PyPI yet" is false since
  2.0 (PyPI `accessible-line-mcp`); show the `uvx accessible-line-mcp` client command next to the
  clone one. Keep the clone path (dev and the bundled `.mcp.json`).
- Drift guard: a unit test asserts both READMEs have the same fenced code blocks in the same
  order (zh-TW may not lag behind a changed command or config shape) and the same `##`/`###`
  heading count.

### 2. Codex verification (headless `codex exec`, codex-cli 0.179.0)
Facts from Codex source (Context7, `openai/codex`):
- Stdio MCP servers get only a fixed env allowlist (on Windows PATH, APPDATA, LOCALAPPDATA,
  USERPROFILE, TEMP, …); other variables need `env_vars = [...]` (names, values read from the
  Codex process) or `env = {...}`. So `ACCESSIBLE_LINE_CONFIG` / `ACCESSIBLE_LINE_AUDIT` do **not**
  reach the server today.
- MCP tool approval: a tool with `readOnlyHint` runs without approval; others (our
  `send_message`, `schedule_message`, settings tools) need approval. Under approval policy
  `never` (exec without a reviewer) they are denied ("MCP tool call requires approval, but
  approval policy is never"). Per-tool override: `[mcp_servers.line.tools.send_message]
  approval_mode = "approve"`, or server-wide `default_tools_approval_mode`.
- Timeouts: `startup_timeout_sec` (default 10 s) and `tool_timeout_sec` (default 60 s);
  `read_messages` with scrolling or an `auto_popout` send can take longer than the default.

Changes:
- `.codex/config.toml` (project scope, trusted projects only): add
  `env_vars = ["ACCESSIBLE_LINE_CONFIG", "ACCESSIBLE_LINE_AUDIT"]` (forwarded only when set) and
  `tool_timeout_sec = 120`. No approval override in the repo file: approving sends stays the
  user's choice; the README shows the per-tool line as an opt-in for headless use.
- `scripts/codex_e2e.py` (new, reusable, synthetic): like `smoke.py`, writes a throwaway
  `.tmp/codex-config.json` (only `--chat`, default Keep Memo; `start_tray: false`;
  `send_enabled`; optional `--auto-popout --hand-back`) and `.tmp/codex-audit.jsonl`, then runs
  `codex exec --json --ephemeral -C <repo> --output-schema <schema> -o <last message>` with the
  config overrides it needs (`-c` for approval of `send_message` only, sandbox read-only), and a
  prompt: call `get_status` → `list_allowed_chats` → `read_messages(chat, 5)` →
  `send_message(chat, "accessible-LINE codex <time>", dry_run=false)`; reply only with the
  schema (tool names, ok flags, field names seen, `send.status`), never message text.
  The script parses the JSONL events in memory: for each `line` MCP tool call it prints tool
  name, status, whether `structuredContent` was present and its top-level keys; never values,
  never writes the raw events to disk. Exit 0 only if all four calls succeeded with structured
  content and the send reports `sent` or `unconfirmed`. `--send` is required for the real send
  (otherwise `dry_run=true`), mirroring `smoke.py`.
  Trust: the project `.codex/config.toml` loads only in a trusted project, and Codex looks
  trust up by the exact folder, project root or git root (a linked worktree is its own root;
  trusted parent folders do not count). Neither this worktree nor the main checkout is
  trusted, and `--trust` would persist trust in the user's Codex config. So the script reads
  `.codex/config.toml` with `tomllib` and passes its `[mcp_servers.line]` keys as `-c`
  session flags (same values; harmless when the project is trusted too). It also passes
  `--ignore-user-config` (auth still comes from `CODEX_HOME`) so the user's other MCP servers
  and approval settings do not affect the result, and states it in the output.
- Live run (LINE in the background, user idle via `.tmp/wait_ready.py`), real send to Keep
  Memo. Record the result, Codex version and needed flags in `research/codex-exec.md` (no chat
  content).
- READMEs: Codex block gains `tool_timeout_sec`, the `env_vars` note, the approval behaviour
  for headless `codex exec` and "tested with codex-cli 0.179.0 (exec, 2026-12-19)".
- ROADMAP: check "verify Codex" and README.zh-TW; remove "at least one more agent".

### 3. MCP registry prep (no publish)
- `research/mcp-registry.md`: the official flow from primary sources (registry docs,
  `mcp-publisher`, server.json schema, PyPI ownership via `mcp-name:` in the README / PyPI long
  description, GitHub namespace auth, versioning, verification URL).
- `server.json` at the repo root, `$schema`
  `https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json` (latest
  released, draft-07): name `io.github.tingtmu/accessible-line-mcp`, `title`, `description`
  (≤ 100 chars, says Windows: the schema has no platform field), `version` = pyproject version,
  `repository {url, source: github}`, `websiteUrl`, `packages[0]`: `registryType: pypi`,
  `registryBaseUrl: https://pypi.org`, `identifier: accessible-line-mcp`, `version`,
  `runtimeHint: uvx`, `transport {type: stdio}`. No `environmentVariables` (all optional;
  the defaults work).
- README.md: `<!-- mcp-name: io.github.tingtmu/accessible-line-mcp -->` (hidden comment is
  explicitly accepted; the name must be followed by whitespace or `-->`). It reaches PyPI only
  with the next release (2.5.0), so publishing must wait for that release. Not added to
  README.zh-TW (not the long description).
- Tests (`tests/test_docs.py`, with the README parity test): server.json version == pyproject version, package
  identifier == project name, server name appears as `mcp-name:` in README.md, and (when
  `jsonschema` is importable, it is via `mcp`) server.json validates against a vendored copy
  of the schema in `tests/fixtures/server.schema.json` (offline; schema URL recorded in the
  file and the research note).
- `docs/RELEASING.md`: step 2 also bumps `server.json` (`version` and `packages[0].version`);
  a new final step "Publish to the MCP registry (after PyPI has the version)" with the exact
  commands; one-time setup: install `mcp-publisher`, `mcp-publisher login github`.

### 4. CHANGELOG `[Unreleased]`
Added: README.zh-TW; `server.json` + `mcp-name` (registry-ready); `scripts/codex_e2e.py`.
Changed: `.codex/config.toml` forwards the config/audit overrides and raises the tool
timeout; README Codex notes; README no longer says "not on PyPI yet".

## Out of scope / risks
- Publishing to the registry; tagging; releasing.
- The A2 README section if it lands later (noted in the report).
- Translation drift beyond code blocks/headings is not machine-checked; the README says the
  English one wins on conflict.
- Privacy: the script never prints message text or chat names other than `--chat`; Codex's
  final message is "DONE" and not printed; JSONL events stay in memory.

## Verification
ruff, pytest (new tests), `privacy_check.py`; live `codex_e2e.py --send` (Keep Memo); Sonnet
verifier reruns unit tests + `scripts/smoke.py`; Opus review of the diff; CI green after push.

## Review outcome (Opus, plan stage) — changes adopted
- Reviewer: `read_messages` is not read-only, so headless Codex would deny it. Checked live:
  Codex's `auto` mode also lets non-destructive, closed-world tools run, and `read_messages`
  ran without approval. Only destructive tools (`send_message`, `schedule_message`, settings
  tools) need it; README and script approve `send_message` only.
- Privacy: whatever `read_messages` returns goes to the model provider. Order is changed to
  `get_status` → `send_message` (synthetic text) → `list_allowed_chats` → `read_messages(limit=1)`,
  so the model only sees the synthetic message (the preview and last message are ours).
- No `--output-schema` / `-o`: prompt "reply only DONE"; pass/fail comes from the JSONL
  `mcp_tool_call` items (field names checked against a real run; no parser unit test: the
  live run is the check). Codex stderr is captured, only its line count is printed.
- First a run without `--send` (dry run) to confirm the MCP server works under exec's sandbox
  before the real send. No `--dangerously-bypass…`.
- `-c` is deprecated in 0.179.0 but works for nested keys; the script converts only strings,
  numbers, bools and string lists, fails on anything else, and passes `--project <repo>`-style
  cwd by running from the repo root (`-C`). `--ignore-user-config` also drops the user's model
  and sandbox settings: said in the output.
- Dropped: `--auto-popout/--hand-back` in the Codex script (smoke.py covers it); the vendored
  schema + jsonschema test (one-off validation now; `mcp-publisher validate` in RELEASING).
- RELEASING: publish after PyPI shows the README with `mcp-name`; versions are immutable
  (metadata fix = `X.Y.Z-1` prerelease); re-login when the token expires.
- The parity test makes A2's README section need a zh-TW twin: coordinate (note to A2; if A2
  lands first, translate it here).
