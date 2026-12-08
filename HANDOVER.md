# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-08)
- M0 (scaffold, docs, inspector, repo) and M1 (read-only tools + settings tools) are done
  and pushed to `main` at https://github.com/tingtmu/accessible-LINE. CI passes on 3.12 and 3.13.
- Tools: `get_status`, `list_allowed_chats`, `read_messages`, `update_settings`,
  `set_chat_permission`. `send_message` is not registered yet (M2).
- Live-verified on LINE 26.6.0.4004 (English UI) against Keep Memo via `scripts/smoke.py`.
- **M2 plan written and reviewed: `plan/002-m2-send.md`** (not committed yet). Its section
  "Changes from the Opus adversarial review" overrides the earlier parts. The user approved
  handing implementation to a new session.

## Next: implement M2 per `plan/002-m2-send.md`
1. Step 1 experiment first (`.tmp/send_experiment.py`, Keep Memo only, shapes only), including
   the extra probes in review item 7. Record results in `research/line-uia-tree.md`.
   **Decision gate:** if neither a new Send button nor the Edit's own Invoke sends without
   changing foreground/z-order, stop and ask the user. No focus/keys/clipboard fallback.
2. Then Steps 2-7 with the review changes: abort flag + `fut.cancel()` on timeout,
   pre-written `send` attempt entry, conditional clears only, header re-check before Invoke,
   `ambiguous` on every send path, `pending_review` rule, settings loaded inside `send_lock`.
3. Verifier (Sonnet): unit tests + `scripts/smoke.py --send`. Then Opus review of the diff,
   ruff + pytest + privacy check, commit (include the plan file), CI green.

## Waiting on the user (optional, ask when relevant)
- Approve the `line` server in Claude Code if `claude mcp list` still shows "Pending approval".
- Trust the project in Codex so `.codex/config.toml` loads. Codex integration is unverified.
- Pop Keep Memo out into its own window once, to learn the popped-out window class
  (`research/line-uia-tree.md` "Still unknown"); also useful for the M2 popped-out probe.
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
- `UiaWorker.call` currently does not cancel a timed-out future (M2 plan fixes this).
- Returning a plain `dict` from tools gives text JSON, not `structuredContent` (roadmap item).
- Known limitation, documented in the README: allowlisted names that prefix another chat's
  name followed by ", " can collide. Headers must match exactly, so group headers with a
  `(N)` suffix don't match yet.
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are English.
