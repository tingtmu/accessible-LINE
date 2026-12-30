"""Live end-to-end smoke test over real MCP stdio against a running LINE Desktop.

Usage:  uv run python scripts/smoke.py [--chat "Keep Memo"] [--group [--at NAME]] [--show]
        [--send]

- Starts `accessible-line-mcp` as an MCP stdio server with a throwaway config in
  .tmp/ that allowlists only --chat (default: Keep Memo, your private self-chat).
- Calls every tool and asserts the server ran in the background: foreground
  window, mouse cursor and clipboard are unchanged after each call.
- send_message runs as a dry run and on refusal paths. Only with --send does it send one
  REAL message ("accessible-LINE smoke <time>") to --chat: use your own Keep Memo.
  Keep LINE in the background (sends refuse while LINE is the active window).
- With --group the message also carries "@" in spots that must NOT open LINE's mention list
  (after a letter, CJK character or punctuation), and the real send must report "sent" (the
  last message equals the text). Pass --at with the start of a member's name so the list
  would have a match if it opened (default "x").
- Output is shape-redacted unless --show (prints real text to your terminal).
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from accessible_line import winapi
from accessible_line.errors import MESSAGES
from accessible_line.inspect_cli import shape

ROOT = Path(__file__).resolve().parent.parent
TMP = ROOT / ".tmp"
POPOUT_TOOLS = ("read_messages", "search_messages", "send_message", "view_attachment")
IMAGE_TOOL = "view_attachment"  # an image block, no structuredContent (plan/030)


def background_state() -> tuple:
    # The cursor is reported but not asserted: the user's own mouse movement would
    # make it flaky. Foreground window and clipboard must never change.
    return (winapi.foreground_window(), winapi.clipboard_sequence(), winapi.cursor_pos())


def redact(obj, show: bool):
    if show:
        return obj
    if isinstance(obj, str):
        return shape(obj)
    if isinstance(obj, dict):
        return {k: (v if k in ("name", "chat_name") else redact(v, show)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v, show) for v in obj]
    return obj


async def run(
    chat: str, show: bool, send: bool, group: bool, at: str, popout: bool, hand_back: bool
) -> int:
    TMP.mkdir(exist_ok=True)
    cfg = TMP / "smoke-config.json"
    cfg.write_text(
        json.dumps(
            {
                "send_enabled": True,
                "start_tray": False,  # no tray for a throwaway config
                "auto_popout": popout,
                "hand_back_focus": hand_back,
                "chats": [
                    {"name": chat, "read": True, "send": True, "group": group, "attachments": True}
                ],
            }
        )
    )
    env = {
        **os.environ,
        "ACCESSIBLE_LINE_CONFIG": str(cfg),
        "ACCESSIBLE_LINE_AUDIT": str(TMP / "smoke-audit.jsonl"),
    }
    # The interpreter running this script (the project venv): no second `uv run` sync, which
    # fails on Windows while another MCP server holds the venv's entry-point .exe open.
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "accessible_line.server"], env=env
    )
    failures = 0
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        listed = (await session.list_tools()).tools
        tools = sorted(t.name for t in listed)
        print("tools:", tools)
        no_schema = [t.name for t in listed if not (t.output_schema or {}).get("properties")
                     and t.name != IMAGE_TOOL]  # fmt: skip
        if no_schema:  # plan/013: every tool publishes an outputSchema
            failures += 1
            print("!! tools without an outputSchema:", no_schema)

        bad = "__definitely_not_allowed__"
        today = datetime.now().date().isoformat()
        text = "accessible-LINE smoke " + datetime.now().isoformat(timespec="seconds")
        if group:  # "@" spots that do not open LINE's mention list (plan/005)
            text += f" a@{at} 你好@{at} (@{at} ,@{at} [x]@{at} a＠{at}"
        text += "\nline two\n\nline four"  # plan/028
        calls = [  # (tool, args, expect_error)
            ("get_status", {}, False),
            ("list_allowed_chats", {}, False),
            ("read_messages", {"chat_name": chat, "limit": 5}, False),
            # More than LINE has loaded: scrolls a popped-out chat up and back (plan/008).
            ("read_messages", {"chat_name": chat, "limit": 150}, False),
            # One day (plan/029): only that day, and coverage says if it is complete.
            (
                "read_messages",
                {"chat_name": chat, "limit": 300, "since": today, "until": today},
                False,
            ),
            ("read_messages", {"chat_name": chat, "since": "yesterday"}, True),
            ("read_messages", {"chat_name": bad}, True),
            # LINE's own search, then back to the bottom (plan/032).
            ("search_messages", {"chat_name": chat, "keyword": "smoke", "limit": 2}, False),
            ("search_messages", {"chat_name": bad, "keyword": "smoke"}, True),
            # The newest photo, video or sticker, if one is loaded (plan/030). Not saved.
            (IMAGE_TOOL, {"chat_name": chat}, False),
            (IMAGE_TOOL, {"chat_name": bad}, True),
            ("send_message", {"chat_name": chat, "text": text, "dry_run": True}, False),
            ("send_message", {"chat_name": bad, "text": text}, True),
            ("send_message", {"chat_name": chat, "text": "two\nlines", "dry_run": True}, False),
            ("send_message", {"chat_name": chat, "text": "a\ttab", "dry_run": True}, True),
        ]
        if group:
            for refused in (f"hi @{at}", f"hi\n@{at}"):
                calls.append(("send_message", {"chat_name": chat, "text": refused,
                                               "dry_run": True}, True))  # fmt: skip
        if send:
            calls.append(("send_message", {"chat_name": chat, "text": text}, False))
        calls += [
            ("update_settings", {"changes": {"dry_run_default": True}}, False),
            ("update_settings", {"changes": {"dry_run_default": False}}, False),
            # Disabling dry_run_default is a widening change: sends now await human review.
            ("send_message", {"chat_name": chat, "text": text, "dry_run": True}, True),
            # A chat the agent adds cannot be read before the user approves it (plan/034).
            ("set_chat_permission", {"chat_name": bad, "read": True}, False),
            ("read_messages", {"chat_name": bad}, True),
        ]
        added = False  # the agent gave itself a chat: the read after it must wait
        for name, args, expect_error in calls:
            before = background_state()
            result = await session.call_tool(name, args)
            after = background_state()
            payload: Any = result.structured_content
            raw = "".join(getattr(c, "text", "") for c in result.content)
            if name == IMAGE_TOOL and not expect_error:
                if result.is_error and "attachment_not_found:" in raw:
                    print(f"\n== {name}: nothing to view in this chat, SKIPPED")
                    if before[:2] != after[:2] and not popout:
                        failures += 1
                        print("!! foreground window or clipboard changed")
                    continue
                kinds = [c.type for c in result.content]
                if not result.is_error and (payload is not None or kinds != ["text", "image"]):
                    failures += 1
                    print(f"!! {name}: expected one text and one image block, got", kinds)
            elif not result.is_error:  # plan/013: structuredContent mirrors the text JSON
                try:
                    same = payload is not None and payload == json.loads(raw)
                except json.JSONDecodeError:
                    same = False
                if not same:
                    failures += 1
                    print(f"!! {name}: structuredContent missing or differs from the text")
            if payload is None:
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    payload = {"text": raw}
            ok_bg = before[:2] == after[:2]
            if not ok_bg and popout and not hand_back and name in POPOUT_TOOLS:
                print("   (LINE came to the front: expected for an auto_popout pop-out)")
                ok_bg = before[1] == after[1]  # the clipboard must still be untouched
            moved = " (cursor moved, likely by you)" if before[2] != after[2] else ""
            print(f"\n== {name}({args}) error={result.is_error} background_ok={ok_bg}{moved}")
            print(json.dumps(redact(payload, show), ensure_ascii=False, indent=1)[:2500])
            if not ok_bg:
                failures += 1
                print("!! foreground window or clipboard changed")
            if name == "read_messages" and args.get("limit") == 150 and not result.is_error:
                print("   scrolled:", payload.get("scrolled"), "reached_top:",
                      payload.get("reached_top"), "count:", payload.get("count"))  # fmt: skip
            if name == "search_messages" and not result.is_error:
                print("   count:", payload["count"], "of", payload["total_hits"])
                failures += bool(payload.get("chat_not_restored"))
            if name == "read_messages" and "until" in args and not result.is_error:
                print("   coverage:", payload.get("coverage"), "count:", payload.get("count"),
                      "undated:", payload.get("undated"), "dates:",
                      sorted({m.get("date") for m in payload["messages"]}, key=str))  # fmt: skip
                if (
                    "coverage" not in payload
                    or len({m.get("date") for m in payload["messages"]}) > 1
                ):
                    failures += 1
                    print("!! dated read without coverage or with more than one day")
            if name == "list_allowed_chats" and not result.is_error:
                names = {c["name"] for c in payload["chats"]}
                if names != {chat}:
                    failures += 1
                    print("!! list returned unexpected chats")
            if name == "send_message" and expect_error:
                err = "".join(getattr(c, "text", "") for c in result.content)
                print("   error code:", next((c for c in MESSAGES if f"{c}:" in err), "?"))
            if name == "send_message" and not expect_error and not args.get("dry_run"):
                if result.is_error or payload.get("status") != "sent":
                    failures += 1
                    print("!! real send did not report sent")
            if name == "read_messages" and added and "read_pending_review:" not in raw:
                failures += 1
                print("!! a chat the agent added was not held back for approval")
            added = added or name == "set_chat_permission"
            if result.is_error != expect_error:
                failures += 1
                print("!! unexpected error state")
    print(f"\nsmoke: {'OK' if failures == 0 else f'{failures} FAILURE(S)'}")
    return 1 if failures else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat", default="Keep Memo")
    ap.add_argument("--show", action="store_true", help="print real text (local terminal only)")
    ap.add_argument("--group", action="store_true", help="--chat is a group (popped-out window)")
    ap.add_argument("--send", action="store_true", help="send one REAL message to --chat")
    ap.add_argument("--at", default="x", help="with --group: start of a member's name")
    ap.add_argument("--auto-popout", action="store_true", help="turn on auto_popout")
    ap.add_argument("--hand-back", action="store_true", help="turn on hand_back_focus")
    args = ap.parse_args()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    return asyncio.run(
        run(args.chat, args.show, args.send, args.group, args.at, args.auto_popout, args.hand_back)
    )


if __name__ == "__main__":
    raise SystemExit(main())
