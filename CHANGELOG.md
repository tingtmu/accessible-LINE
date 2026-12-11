# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-11

### Added
- First feature set (never published before): M0 foundation, M1 read (`list_allowed_chats`,
  `read_messages`) and M2 send (`send_message`) over UI Automation and `PostMessage`, with an
  allowlist, audit log, rate limit and review gate.
- `get_status` reports the LINE version (read from `LINE.exe`'s file version), whether it
  is within the tested series (`supported` / `untested` / `unknown`) and a warning when it
  is not. The version never blocks anything: structural checks fail closed.
- Release tooling: `CHANGELOG.md`, `docs/RELEASING.md`, a tag-triggered release workflow
  (PyPI trusted publishing) and a `uv build` check in CI.
- Group chats can be read and sent to when the chat's config entry has `"group": true`. LINE's
  group header is `<name>, <N people>` (zh-TW `N人`); a group entry matches only a popped-out
  window titled exactly the chat name (new code `group_not_popped_out` otherwise). Entries
  without `group` keep exact header matching, so a renamed group cannot pass as a contact.
- `send_message` refuses, in a group chat, an `@` / `＠` at the start of the message or after
  a space, with the new code `mention_text`: that is where LINE opens its mention suggestions
  (observed live). `@` elsewhere (an email address, after CJK text) is sent.
- `scripts/smoke.py --group` for a group chat.
- Package metadata: classifiers, project URLs and license file.

### Changed
- `send_message` refuses any line break (LF, CR, CRLF, VT, FF, NEL, U+2028/2029, including a
  trailing one, or one in `message_prefix`) with the new error code `multiline_text`
  (it was `invalid_text`). Nothing is posted to LINE.
- If LINE's main window is visible but its layout is not recognized, tools now fail with
  `ui_not_recognized` (it was reported as `line_hidden`), and `get_status` shows
  `main_window: "unrecognized"`.
- The PyPI distribution is named `accessible-line-mcp` (it was `accessible-line`) so that
  `uvx accessible-line-mcp` works. The import package and the command names are unchanged.
  Run `uv sync` again after pulling this change (close any running MCP server first: Windows
  cannot replace its `.exe`).

