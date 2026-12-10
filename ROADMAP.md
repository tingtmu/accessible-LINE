# Roadmap

Status: **M0 (foundation), M1 (read) and M2 (send) done.** Windows only.

## Next
- **M2 follow-ups**
  - Live-verify reading and sending in a popped-out chat window, and AutoSuggest (`@`
    mentions) in a group.
  - Switching chats in the background is not possible (row Invoke and a posted row click both
    bring LINE to the front), so it is off by default. Revisit only with a new mechanism.
  - Multi-line messages (a posted Return sends; Shift+Return cannot be posted).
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
