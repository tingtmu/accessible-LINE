# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-08)
- M0 (scaffold, docs, inspector, repo) and M1 (read-only tools + settings tools) are done
  and pushed to `main` at https://github.com/tingtmu/accessible-LINE. CI passes on 3.12 and 3.13.
- Tools: `get_status`, `list_allowed_chats`, `read_messages`, `update_settings`,
  `set_chat_permission`. `send_message` is deliberately not registered until M2.
- Live-verified on LINE 26.6.0.4004 (English UI) against Keep Memo via `scripts/smoke.py`:
  - all tools work;
  - foreground window and clipboard are unchanged.
- Approved plan: `plan/001-m0-m1-foundation.md`. Its "Changes from the Opus adversarial
  review" section overrides the earlier parts.

## Next: M2 send_message (user has not started it yet; ask before starting)
1. Write `plan/002-m2-send.md`, then run the Opus adversarial review on it.
2. Experiment on Keep Memo only (the user allows test messages to stay there):
   - `SetValue` on `AutoSuggestTextArea`;
   - read the value back;
   - check whether a Send button appears (inspect, `--show-names` only for the user's eyes);
   - `Invoke` it.
   - If there is no button, test the Edit's own `Invoke`. Any focus-taking fallback must be
     opt-in and off by default.
3. Enforce the existing settings:
   - `send_enabled`, per-chat `send`, `max_length`;
   - `rate_limit` (count `send` events in the audit log);
   - `message_prefix`, and `dry_run` (default `dry_run_default`).
   - The audit entry records the message length only.
4. Add `send_message` to `scripts/smoke.py`, assert the background state, and update README/ROADMAP.

## Waiting on the user (optional, ask when relevant)
- Approve the `line` server in Claude Code (`claude mcp list` shows "Pending approval").
- Trust the project in Codex so `.codex/config.toml` loads. Codex integration is unverified.
- Pop Keep Memo out into its own window once, to learn the popped-out window class
  (`research/line-uia-tree.md` "Still unknown").
- Switch LINE to 繁體中文 once for a redacted zh-TW dump, to confirm `parsing.py` tokens.
- Optionally fill `.tmp/private-terms.txt` (real names, gitignored) so
  `scripts/privacy_check.py` does more than structural checks.

## Gotchas
- Never print real chat names or messages into the conversation or files. Use
  `accessible-line-inspect` (shape-redacted) and `smoke.py` without `--show`.
- In the Bash tool, long `<<'EOF'` heredocs with mixed quotes sometimes fail to parse. Write a
  script file to the scratchpad and run it instead.
- `uiautomation` must be imported only on the worker thread. Its logger is silenced in
  `worker.init_uiautomation`.
- Returning a plain `dict` from tools gives text JSON, not `structuredContent` (roadmap item).
- Known limitation, documented in the README: allowlisted names that prefix another chat's
  name followed by ", " can collide. Headers must match exactly, so group headers with a
  `(N)` suffix don't match yet.
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are English.
