# Codex CLI as an MCP client, headless (`codex exec`) (2026-12-19)

Tested: codex-cli 0.179.0 on Windows 11, accessible-line-mcp 2.4.0 (checkout), LINE 26.6,
`scripts/codex_e2e.py` (Keep Memo, one real send). Facts from the Codex source are from
`openai/codex` (`codex-rs/rmcp-client/src/utils.rs`, `codex-rs/core/src/mcp_tool_call.rs`,
`codex-rs/config/src/mcp_types.rs`, `codex-rs/config/src/loader/mod.rs`), read via Context7.

## Result
`get_status` → `send_message` (real, `status: sent`) → `list_allowed_chats` →
`read_messages(limit=1)`: all `completed`, each with `structured_content` (Codex keeps the
MCP `structuredContent`; the `--json` item is `{"type": "mcp_tool_call", "server", "tool",
"arguments", "result": {"content", "structured_content", "_meta"}, "error", "status"}` in an
`item.completed` event). The `read-only` sandbox (`--sandbox read-only`) applies to shell
commands, not to the MCP server: UIA reads and `PostMessage` input worked under it.

## Settings that matter
- **Approval.** Codex's default (`auto`) asks unless a tool is `readOnlyHint`, or is both
  `destructiveHint: false` and `openWorldHint: false`. Ours that need approval:
  `send_message`, `schedule_message` (destructive, open world), `update_settings`,
  `set_chat_permission` (destructive). `get_status`, `list_allowed_chats`,
  `list_scheduled_messages` (read-only), `read_messages` and `cancel_scheduled_message` (not
  destructive, closed world) run freely; `read_messages` without approval was observed. In
  exec (no reviewer configured) a call needing approval fails: `MCP tool call cancelled:
  interactive approval is unavailable in exec mode` (observed). Opt-in per tool (the script
  approves only `send_message`): `[mcp_servers.line.tools.send_message] approval_mode =
  "approve"` (also `prompt`, `writes`, `auto`; server-wide `default_tools_approval_mode`). Not tested: a user config with
  `approvals_reviewer = "auto_review"`, which may route the call to an automatic reviewer.
- **Environment.** Stdio servers get only a fixed list (Windows: PATH, PATHEXT, SYSTEMROOT,
  USERPROFILE, APPDATA, LOCALAPPDATA, TEMP, TMP, …). `ACCESSIBLE_LINE_CONFIG` /
  `ACCESSIBLE_LINE_AUDIT` need `env_vars = [...]` (names; values read from Codex's own
  environment) or `env = {...}`. The repo's `.codex/config.toml` now forwards both.
- **Timeouts.** `startup_timeout_sec` default 10 s (we use 30: the first `uv run` may sync);
  `tool_timeout_sec` default 60 s (we use 120: scrolling reads, a first `auto_popout`).
- **Project config trust.** `.codex/config.toml` loads only when the exact folder, project
  root or git root is trusted (a linked worktree is its own root; a trusted parent folder does
  not count). `codex exec --trust` would save trust in the user's config. The script passes
  the same keys as `-c mcp_servers.line.<key>=<value>` instead (`-c` is "deprecated" in
  0.179.0 but still applies nested keys; TOML arrays parse).
- **Windows launch.** `codex` on PATH is `codex.cmd` (npm shim): resolve it with
  `shutil.which`, and pass the prompt on stdin (`-`) to avoid cmd.exe quoting.
- `--ignore-user-config` drops the user's MCP servers, model and sandbox settings; auth still
  comes from `CODEX_HOME`. `--ephemeral` writes no session files.

## Privacy
Whatever a tool returns goes to the model provider. The script sends the test message first
and reads only `limit=1`, so the model sees the test message only; without `--send` it calls
`get_status` and a dry-run send only. Codex's stderr is counted, never printed.
