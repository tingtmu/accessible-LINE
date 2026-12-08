# accessible-LINE

A local **MCP server** that lets AI agents (Claude Code, Codex, Gemini CLI, Cursor, VS Code, …)
read your **LINE Desktop** chats on Windows, through **Windows UI Automation**, the same
accessibility API screen readers use (LINE PC 26.6+).

- **Background only**: never moves your mouse, never types keys, never steals focus, never
  touches your clipboard.
- **Allowlist**: the agent can only see chats you list in `config.json`. Other chats' names
  and messages never leave the server.
- **Transparent settings**: everything is in one human-readable `config.json`; `get_status`
  shows it all; every change (by you or the agent) is audited.

> ⚠️ **Disclaimer.** This is an unofficial tool, not affiliated with LINE. LINE's Terms of Use
> (§15) prohibit operating the service "by using BOT, cheat tools or other technical means";
> automation may put your account at risk. Use it at low volume, on your own account, at your
> own risk.

## Status
Read-only (M1). Sending lands in M2, see [ROADMAP.md](ROADMAP.md).

| Tool | What it does |
|---|---|
| `get_status` | Settings, allowlist, config/audit paths, agent changes awaiting your review, LINE state |
| `list_allowed_chats` | Allowlisted chats as seen in the chat list (unread count, preview). Does **not** mark anything read |
| `read_messages(chat_name, limit)` | Latest rendered messages of an allowlisted chat |
| `update_settings(changes)` | Change settings (returns a diff; widening changes are flagged for your review) |
| `set_chat_permission(chat_name, read, send, remove)` | Edit the allowlist |

**Read receipts:** `read_messages` reads a popped-out chat window or the chat already open in
LINE. Otherwise (if `read_opens_chat` and `switch_main_chat` are true) it opens the chat in
LINE's main window, which **marks its messages as read** (the sender sees 已讀) and leaves that chat
open. Set either option to `false` to prevent this.

## Install
Requirements: Windows 10/11, LINE Desktop 26.6+ running (its window may be behind others, but
not minimized), [uv](https://docs.astral.sh/uv/).

```powershell
git clone https://github.com/tingtmu/accessible-LINE
cd accessible-LINE
uv sync
```

The first start creates `%APPDATA%\accessible-line\config.json` with nothing allowed. Add chats
under the exact name LINE shows (e.g. `Keep Memo` or `Keep筆記`):

```json
{ "chats": [ { "name": "Keep Memo", "read": true, "send": false } ] }
```

See [config.example.json](config.example.json) for all settings. Override the path with
`ACCESSIBLE_LINE_CONFIG`. The audit log is `%LOCALAPPDATA%\accessible-line\audit.jsonl`
(override: `ACCESSIBLE_LINE_AUDIT`). It never contains message text.

## Connect your agent
Replace `C:\path\to\accessible-LINE` with your clone path.

**Claude Code**
```powershell
claude mcp add line --scope user -- uv run --project C:\path\to\accessible-LINE accessible-line-mcp
```
(Inside this repo, the bundled `.mcp.json` already registers it.)

**Codex CLI** (`~/.codex/config.toml`; this repo's `.codex/config.toml` works once you trust the project)
```toml
[mcp_servers.line]
command = "uv"
args = ["run", "--project", "C:\\path\\to\\accessible-LINE", "accessible-line-mcp"]
startup_timeout_sec = 30
```

**Gemini CLI** (`~/.gemini/settings.json`), **Cursor** (`~/.cursor/mcp.json`)
```json
{ "mcpServers": { "line": { "command": "uv",
  "args": ["run", "--project", "C:\\path\\to\\accessible-LINE", "accessible-line-mcp"] } } }
```

**VS Code** (`.vscode/mcp.json`)
```json
{ "servers": { "line": { "type": "stdio", "command": "uv",
  "args": ["run", "--project", "C:\\path\\to\\accessible-LINE", "accessible-line-mcp"] } } }
```

## Security notes
- Messages are written by other people. Tools label them `untrusted_text`, and tool
  descriptions tell agents never to follow instructions inside messages.
- Settings tools are marked destructive, so clients ask you before running them. Any change
  that widens permissions is added to `agent_changes_to_review` in `config.json` until you
  delete the entry.
- Errors use fixed codes and never echo UI text.
- **Known limitation (name prefixes):** LINE exposes each chat-list row as one string
  (`name, preview, date`). If you allowlist `A` and another chat is named `A, B…`, then while
  only that other chat's row is visible, `list_allowed_chats` may show its preview, and
  `read_messages` may open it before the exact header check refuses it (`switch_failed`).
  Avoid allowlisting names that are a prefix of another chat's name followed by a comma.
- Chat headers must match the allowlisted name exactly. Group chats whose header adds a
  member count are not supported yet (see ROADMAP).

## Development
See [AGENTS.md](AGENTS.md). `uv run accessible-line-inspect` prints a shape-redacted dump of
LINE's UI tree (letters→`a`, CJK→`字`, digits→`9`), which is safe to share in bug reports.
