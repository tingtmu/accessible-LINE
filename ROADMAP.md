# Roadmap

Status: **M0 (foundation) + M1 (read-only) done.** Windows only.

## Next
- **M2 - send_message**
  - Find out whether LINE shows a Send button once the input has text.
  - Try `ValuePattern.SetValue` + read-back + `Invoke`, and the fallbacks, against Keep Memo.
  - Enforce `send_enabled`, per-chat `send`, `max_length`, `rate_limit` (from the audit log),
    `message_prefix` and `dry_run` (`dry_run_default`).
- **Popped-out chat windows**: confirm their window class with a live dump; add a fixture.
- **zh-TW UI fixture**: one redacted dump with LINE set to 繁體中文; extend `parsing.py` if needed.
- **Group chat headers**: confirm whether they show ` (N)` and match it safely
  (e.g. N must equal the member count in the chat-list row).
- **Structured MCP output**: declare typed return models so clients get `structuredContent`.

## Later
- Read history beyond what's rendered (scroll the message list via UIA ScrollPattern).
- Find chats not visible in the list (via the search box, without focus stealing).
- New-message notifications (UIA events or polling with change detection, token-friendly).
- Simple settings GUI (view/edit config.json, review `agent_changes_to_review`).
- Publish to PyPI (`uvx accessible-line-mcp`); `README.zh-TW.md`.
- Test and document more agents (Gemini CLI, Cursor, VS Code, others); MCP registry listing.
- Audit-log rotation; type checking (pyright) and coverage in CI.
- macOS support (Accessibility/AX API), if there is demand.
