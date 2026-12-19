"""`accessible-line-inspect`: dump LINE's UI Automation tree, redacted by default.

Default output replaces every Name with its *shape* (letters -> a, CJK -> 字,
digits -> 9, other symbols -> *, punctuation/whitespace kept, a few known
date/time tokens kept). This shows formats without revealing content.

--show-names writes real names, and only to a file under .tmp/ (gitignored).
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import unicodedata
from pathlib import Path

from . import winapi
from .line_ui import MAIN_CLASS
from .nodes import Node, UiaNode, find_first
from .parsing import SHAPE_KEEP_TOKENS
from .worker import UiaWorker

# Anchored to the repo checkout (gitignored .tmp/), not the current directory.
TMP_DIR = Path(__file__).resolve().parents[2] / ".tmp"


def _is_cjk(ch: str) -> bool:
    return unicodedata.name(ch, "").startswith(("CJK", "HIRAGANA", "KATAKANA", "HANGUL"))


def shape(text: str) -> str:
    """Privacy-preserving shape of a string."""
    out: list[str] = []
    i = 0
    while i < len(text):
        for tok in SHAPE_KEEP_TOKENS:
            end = i + len(tok)
            if text.startswith(tok, i) and _boundary(text, i, end):
                out.append(tok)
                i = end
                break
        else:
            ch = text[i]
            if ch.isdigit():
                out.append("9")
            elif _is_cjk(ch):
                out.append("字")
            elif ch.isalpha():
                out.append("a")
            elif ch.isspace() or (ch.isascii() and not ch.isalnum()):
                out.append(ch)
            else:
                out.append("*")
            i += 1
    return "".join(out)


def _boundary(text: str, start: int, end: int) -> bool:
    before = text[start - 1] if start > 0 else " "
    after = text[end] if end < len(text) else " "
    return not (before.isascii() and before.isalnum()) and not (after.isascii() and after.isalnum())


def dump_node(node: Node, *, show_names: bool, patterns: bool, max_nodes: int) -> dict:
    count = 0

    def rec(n: Node) -> dict:
        nonlocal count
        count += 1
        d: dict = {"type": n.control_type, "class": n.class_name}
        if n.name:
            d["name"] = n.name if show_names else shape(n.name)
        if patterns and isinstance(n, UiaNode):
            d["patterns"] = n.patterns()
        kids = []
        for c in n.children():
            if count >= max_nodes:
                d["truncated"] = True
                break
            kids.append(rec(c))
        if kids:
            d["children"] = kids
        return d

    return rec(node)


def to_text(d: dict, depth: int = 0) -> list[str]:
    name = f' "{d["name"]}"' if "name" in d else ""
    pats = f" [{','.join(d['patterns'])}]" if d.get("patterns") else ""
    lines = [f"{'  ' * depth}{d['type']} {d['class']}{name}{pats}"]
    for c in d.get("children", []):
        lines.extend(to_text(c, depth + 1))
    if d.get("truncated"):
        lines.append(f"{'  ' * (depth + 1)}... (truncated)")
    return lines


def collect(show_names: bool, patterns: bool, max_nodes: int) -> list[dict]:
    import uiautomation as auto

    result = []
    for w in winapi.line_top_windows():
        entry: dict = {
            "window_class": w.class_name,
            "visible": w.visible,
            "minimized": w.iconic,
        }
        if w.visible and not w.iconic and not w.class_name.startswith("shadow_"):
            control = auto.ControlFromHandle(w.hwnd)
            if control is None:
                continue
            node = UiaNode(control)
            # Only the main window and chat windows: never dump toasts/notifications.
            is_chat = find_first(node, class_name="ChatMessagePanel") is not None
            if node.class_name != MAIN_CLASS and not is_chat:
                entry["skipped"] = "not a main/chat window"
            else:
                entry["tree"] = dump_node(
                    node, show_names=show_names, patterns=patterns, max_nodes=max_nodes
                )
        result.append(entry)
    return result


def _reconfigure(stream: object, encoding: str | None = None, errors: str | None = None) -> None:
    if isinstance(stream, io.TextIOWrapper):  # pytest and some hosts swap in other streams
        stream.reconfigure(encoding=encoding, errors=errors)


def main(argv: list[str] | None = None) -> int:
    # The help text has CJK: a cp1252 console or pipe would raise UnicodeEncodeError.
    _reconfigure(sys.stdout, errors="replace")
    _reconfigure(sys.stderr, errors="replace")
    ap = argparse.ArgumentParser(prog="accessible-line-inspect", description=__doc__)
    ap.add_argument("--show-names", action="store_true", help="real names; written to .tmp/ only")
    ap.add_argument("--patterns", action="store_true", help="list supported UIA patterns (slower)")
    ap.add_argument("--json", action="store_true", help="JSON instead of an indented tree")
    ap.add_argument("--max-nodes", type=int, default=1500)
    ap.add_argument("--all", action="store_true", help="include invisible/tiny windows")
    args = ap.parse_args(argv)

    worker = UiaWorker()
    try:
        windows = worker.call(
            lambda: collect(args.show_names, args.patterns, args.max_nodes), timeout=120
        )
    finally:
        worker.close()
    if not args.all:
        windows = [w for w in windows if "tree" in w]
    if not windows:
        print("No visible LINE window found (is LINE running and not minimized?).", file=sys.stderr)
        return 1

    if args.json:
        text = json.dumps(windows, ensure_ascii=False, indent=1)
    else:
        lines = []
        for w in windows:
            lines.append(
                f"== window class={w['window_class']} visible={w['visible']} "
                f"minimized={w['minimized']}"
            )
            if "tree" in w:
                lines.extend(to_text(w["tree"]))
        text = "\n".join(lines)

    if args.show_names:
        TMP_DIR.mkdir(exist_ok=True)
        out = TMP_DIR / ("line-tree-names." + ("json" if args.json else "txt"))
        out.write_text(text, encoding="utf-8")
        print(
            f"Unredacted dump written to {out} (keep it private; .tmp/ is gitignored).",
            file=sys.stderr,
        )
    else:
        _reconfigure(sys.stdout, encoding="utf-8")
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
