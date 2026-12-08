# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-08)
- M0 (scaffold, docs, inspector, repo) and M1 (read-only tools + settings tools) are done
  and pushed to `main` at https://github.com/tingtmu/accessible-LINE. CI passes on 3.12 and 3.13.
- Tools: `get_status`, `list_allowed_chats`, `read_messages`, `update_settings`,
  `set_chat_permission`. `send_message` is not registered.
- **M2 (send) is ON HOLD by the user's decision.** The Step 1 experiment hit the decision
  gate: `SetValue` writes and reads back exactly, but no Send button appears and the Edit's
  `Invoke` does not send. Results are in `research/line-uia-tree.md` ("Send experiment").
  `plan/002-m2-send.md` Steps 2-7 stay ready if a send path is ever found.
- Uncommitted: that research note, `ROADMAP.md` (M2 marked on hold) and this file.
  Run `scripts/privacy_check.py`, then commit.

## Next (pick with the user)
- Do not start M2 again unless the user chooses a path:
  1. More no-focus probes (other UIA/Legacy patterns on the input or panel).
  2. A separate, opt-in, off-by-default plan for focus + Enter. It breaks the hard rules, so
     it needs the user's explicit approval of that plan first.
- Otherwise work the other ROADMAP items: popped-out chat window class (Keep Memo is popped
  out now, so a live dump gives the class), zh-TW fixture, group header `(N)`, structured
  MCP output, and `UiaNode.invoke` for non-Button controls (use
  `GetPattern(PatternId.InvokePattern)`; `EditControl` has no `GetInvokePattern`).

## Waiting on the user (optional, ask when relevant)
- Approve the `line` server in Claude Code if `claude mcp list` still shows "Pending approval".
- Trust the project in Codex so `.codex/config.toml` loads. Codex integration is unverified.
- Switch LINE to 繁體中文 once for a redacted zh-TW dump, to confirm `parsing.py` tokens.
- Optionally fill `.tmp/private-terms.txt` (real names, gitignored) so
  `scripts/privacy_check.py` does more than structural checks.
- Keep Memo may hold one stray `accessible-LINE experiment ...` message from the experiment;
  the user can delete it.

## Gotchas
- Never run UIA experiments that write to the input box while the user is typing: their
  keystrokes mix into the Value and read-back looks corrupted. Ask them to keep hands off.
- Never print real chat names or messages into the conversation or files. Use
  `accessible-line-inspect` (shape-redacted) and `smoke.py` without `--show`.
- In the Bash tool, long `<<'EOF'` heredocs with mixed quotes sometimes fail to parse. Write a
  script file to the scratchpad and run it instead.
- `uiautomation` must be imported only on the worker thread. Its logger is silenced in
  `worker.init_uiautomation`.
- `UiaWorker.call` does not cancel a timed-out future (the M2 plan has the fix).
- Returning a plain `dict` from tools gives text JSON, not `structuredContent` (roadmap item).
- Known limitation, documented in the README: allowlisted names that prefix another chat's
  name followed by ", " can collide. Headers must match exactly, so group headers with a
  `(N)` suffix don't match yet.
- Scratch experiment scripts are in `.tmp/` (gitignored): `send_experiment.py`, `send_exp*.py`.
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are English.
