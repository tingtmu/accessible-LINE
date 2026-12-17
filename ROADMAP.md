# Roadmap

Status: **M0 (foundation), M1 (read) and M2 (send) done.** Windows only. Current version 1.0.0 (1.1.0 in progress).

## 1.0 (stable release)
Must all be done before tagging 1.0. Order is a suggestion; items marked (user) need the user's
LINE or accounts.

1. [x] **AutoSuggest (`@` mentions) in a group**: live (2-member group, zh-TW UI): the list
   opens only for `@` at the start or after a space. Exactly those are refused with
   `mention_text` before anything is typed; other `@` (email, after CJK or punctuation) are
   sent and confirmed by the group smoke (`plan/005-mention-trigger-only.md`).
2. [x] **zh-TW UI fixture**: live dump with LINE in 繁體中文 (2026-12-10): structure is
   identical (class-based lookup unaffected); group header/row `<name>, 1人`, messages
   `<body>, 下午 9:05`, date `2026年12月10日`. `parsing.py` already handled these; synthetic
   test added. The live smoke (read + real send in a popped-out group) passed in zh-TW.
3. [x] **Group chat headers**: live finding: the header is `"<name>, <N people>"`, not
   `" (N)"`. Groups are opt-in (`"group": true`) and popped-out only: the window title must be
   the bare name (a contact named like the suffix is refused); `plan/004-group-headers.md`.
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

## 1.1 (usability, plan/006)
- [x] Settings app with tray icon: view/edit config, approve `agent_changes_to_review`.
- [x] Opt-in `auto_popout` (header "open in separate window" Button; LINE comes forward).
- [x] `get_status.ready_to_send`: all send blockers at once.

## Known limitation (document in README, not a task)
Switching chats in the background is not possible (row Invoke and a posted row click both
bring LINE to the front), so `read_opens_chat` / `switch_main_chat` / `auto_popout` are off
by default. Chats must be popped out or already open in the main window, or the user opts in
to `auto_popout`. Revisit only with a new mechanism.

## Later (1.x)
- Read history beyond what's rendered (scroll the message list via UIA ScrollPattern).
- Find chats not visible in the list (via the search box, without focus stealing).
- New-message notifications (UIA events or polling with change detection, token-friendly).
- Test and document more agents (Gemini CLI, Cursor, VS Code, others); MCP registry listing.
- macOS support (Accessibility/AX API), if there is demand.
