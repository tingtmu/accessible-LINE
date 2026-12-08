# Registering the server in different agents (2026-12-08)

| Agent | File | Shape |
|---|---|---|
| Claude Code | `.mcp.json` (project) or `claude mcp add NAME --scope user -- CMD...` | `{"mcpServers":{"line":{"command":"uv","args":[...]}}}` |
| Codex CLI | `~/.codex/config.toml` or `.codex/config.toml` (trusted projects only) | `[mcp_servers.line]` `command`, `args`, `startup_timeout_sec` (default 10 s; raise it for the first `uv` sync) |
| Gemini CLI | `~/.gemini/settings.json` / `.gemini/settings.json` | `mcpServers` like Claude. Avoid underscores in names. Stdio servers need a trusted folder |
| Cursor | `~/.cursor/mcp.json` / `.cursor/mcp.json` | `mcpServers` like Claude (unverified) |
| VS Code | `.vscode/mcp.json` | `{"servers":{"line":{"type":"stdio","command":...}}}` |

- Use `uv run --project <path> accessible-line-mcp` so the working directory does not matter.
- Claude Code reads `AGENTS.md` only when there is no `CLAUDE.md`. The documented pattern is a
  `CLAUDE.md` containing `@AGENTS.md`.
