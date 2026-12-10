# Roadmap

Status: **M0 (foundation), M1 (read) and M2 (send) done.** Windows only. Current version 0.1.0.

## 1.0 (stable release)
Must all be done before tagging 1.0. Order is a suggestion; items marked (user) need the user's
LINE or accounts.

1. [ ] **Live-verify AutoSuggest (`@` mentions) in a group** (user: LINE must be in the
   background). Return may pick a suggestion; either verify the behaviour or detect it and
   refuse with a fixed error code.
2. [ ] **zh-TW UI fixture**: one redacted dump with LINE set to 繁體中文 (user); extend
   `parsing.py` if needed.
3. [ ] **Group chat headers**: confirm whether they show ` (N)` and match it safely
   (N must equal the member count in the chat-list row).
4. [x] **Popped-out chat windows**: live dump confirmed root class `ChatWindow` (Win32 class
   `Qt663QWindowIcon`); synthetic fixture `popout_root` and tests added. Detection is
   structural, not by class name.
5. [x] **Multi-line messages**: a posted Return sends and Shift+Return cannot be posted.
   Refused with the fixed code `multiline_text` before anything is posted; documented.
6. [x] **LINE version compatibility**: supported range documented, `get_status` reports the
   version and support level; a UIA tree that does not match fails closed (fixed error code,
   no data leaked, nothing sent).
7. [~] **Release process**: *prep done, publish pending.* CHANGELOG, `docs/RELEASING.md`,
   tag-triggered release workflow and `uv build` in CI are in place. Still to do (user):
   PyPI pending publisher + `pypi` environment, version bump, tag, GitHub Release, PyPI
   (`uvx accessible-line-mcp`).

## 1.0 should-have
Raises trust and maintainability; may slip to 1.0.x if needed.
- **Structured MCP output**: declare typed return models so clients get `structuredContent`.
- **Docs and agents**: README install/config polish, `README.zh-TW.md`, verify at least one
  more agent (Codex is currently unverified).
- **Audit-log rotation**; type checking (pyright) and coverage in CI.

## Known limitation (document in README, not a task)
Switching chats in the background is not possible (row Invoke and a posted row click both
bring LINE to the front), so `read_opens_chat` / `switch_main_chat` are off by default.
Chats must be popped out or already open in the main window. Revisit only with a new mechanism.

## Later (1.x)
- Read history beyond what's rendered (scroll the message list via UIA ScrollPattern).
- Find chats not visible in the list (via the search box, without focus stealing).
- New-message notifications (UIA events or polling with change detection, token-friendly).
- Simple settings GUI (view/edit config.json, review `agent_changes_to_review`).
- Test and document more agents (Gemini CLI, Cursor, VS Code, others); MCP registry listing.
- macOS support (Accessibility/AX API), if there is demand.
