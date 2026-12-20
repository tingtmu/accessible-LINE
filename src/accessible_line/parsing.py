"""Best-effort parsing of LINE UI strings (English + Traditional Chinese UI).

Observed formats (LINE 26.6, English UI; see research/line-uia-tree.md):
- chat-list row Name:  "<chat name>, [<unread>,] [<N members>,] [<preview>,] <date>"
  (live group rows: "<chat name>, <N members>, [<unread>,] [<preview>,] <date>")
- message item Name:   "<body>, <h:mm AM|PM>"  or a date separator "<Month d, yyyy>"; an own
                       message LINE marks as read ends "<body>, <time>, Read[ <N>]" (live,
                       2026-12-17; N = readers in a group). The marker follows LINE's own
                       time suffix, which a message body cannot reach.
- chat header Button:  "<chat name>" (1:1) or "<chat name>, <N person|N people>" (group;
  live, 2026-12-10). The member token is the same one the chat-list row carries.

Parsing never decides *which* chat is which beyond exact-prefix matching
against allowlisted names.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

# Kept verbatim by the redacting inspector: they reveal format, not content.
SHAPE_KEEP_TOKENS: tuple[str, ...] = tuple(
    sorted(
        {
            "AM", "PM", "Today", "Yesterday", "Read", "Mon", "Tue", "Wed", "Thu", "Fri",
            "Sat", "Sun", "Photo", "Sticker", "Video", "File", "Unread", "messages", "message",
            "上午", "下午", "今天", "昨天", "已讀", "星期", "週", "照片", "貼圖", "影片", "檔案", "未讀",
        },
        key=len,
        reverse=True,
    )
)  # fmt: skip

_MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
    "|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)
_WEEKDAY_EN = r"(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*,? )?"
_WEEKDAY_ZH = r"(?:\s*[（(]?(?:週|星期|周)[一二三四五六日天][)）]?)?"

DATE_RE = re.compile(
    rf"(?:{_WEEKDAY_EN}(?:{_MONTHS})\.? \d{{1,2}}, \d{{4}}"
    rf"|\d{{4}}[年/.-]\d{{1,2}}[月/.-]\d{{1,2}}日?{_WEEKDAY_ZH}"
    rf"|\d{{1,2}}月\d{{1,2}}日{_WEEKDAY_ZH}"
    rf"|\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?{_WEEKDAY_ZH}"
    rf"|Today|Yesterday|今天|昨天)"
)
TIME_RE = re.compile(r"(?:\d{1,2}:\d{2} ?[AP]M|(?:上午|下午) ?\d{1,2}:\d{2}|\d{1,2}:\d{2})")

_READ_MARK = r"(?:Read|已讀)(?: ?\d+)?"
_MSG_TIME_SUFFIX = re.compile(
    rf"^(?P<body>.*), (?P<time>{TIME_RE.pattern})(?P<read>, {_READ_MARK})?$", re.DOTALL
)
# Greedy prefix: strip only the LAST date/time (plus an optional trailing ", <text>").
_ROW_DATE_SUFFIX = re.compile(
    rf"^(?P<pre>.*), (?:{DATE_RE.pattern}|{TIME_RE.pattern})(?:, [^,]*)?$", re.DOTALL
)
_UNREAD = re.compile(r"^\d{1,3}(?:,\d{3})*$")


# Name of the chat-header Button that pops the chat out into its own window (live,
# 2026-12-17, research/m2-send-options.md). Matched by exact name, never by position: its
# neighbours include "Start a call". A name not listed here fails closed.
POPOUT_BUTTON_NAMES: frozenset[str] = frozenset({"Open in separate window", "以個別視窗開啟"})


def row_matches(row_name: str, chat_name: str) -> bool:
    return row_name == chat_name or row_name.startswith(chat_name + ", ")


# Member-count token of group chats, as shown in the header and the chat-list row.
_MEMBER_TOKEN = re.compile(r"\d+ (?:person|people|members?)|\d+ ?(?:人|位成員|名成員)|成員 ?\d+")


def header_matches(header_name: str, chat_name: str) -> bool:
    """Exact header match (1:1 chats)."""
    return header_name == chat_name


def header_member_token(header_name: str, chat_name: str) -> str | None:
    """The member token if `header_name` is `"<chat_name>, <token>"` (a group header).

    Only a *candidate*: a contact can be named "Family, 4 people". `line_ui.shows_chat` also
    checks the window title.
    """
    prefix = chat_name + ", "
    if not header_name.startswith(prefix):
        return None
    token = header_name[len(prefix) :]
    return token if _MEMBER_TOKEN.fullmatch(token) else None


def member_count(token: str | None) -> int | None:
    """The number in a member token ("3 people", "3人", "成員 3"); None if not a token."""
    if not token or not _MEMBER_TOKEN.fullmatch(token):
        return None
    return int(re.search(r"\d+", token).group())  # type: ignore[union-attr]


def row_candidate(row_name: str) -> tuple[str, int | None]:
    """(name, member count or None) of a chat-list row, for the settings app's picker only.

    The name is the text up to the first ", " (a name that itself contains ", " comes out
    cut; the user can still type it). A group row carries a member token right after the
    name, or right after the unread count; never later, where the preview starts. Residual:
    a 1:1 row whose preview is exactly a member token ("3人") still looks like a group."""
    parts = row_name.split(", ")
    token = parts[1] if len(parts) > 1 else None
    if token and _UNREAD.match(token) and len(parts) > 2:
        token = parts[2]
    return parts[0], member_count(token)


@dataclass(frozen=True)
class RowInfo:
    unread: int | None
    preview: str | None


def parse_row(row_name: str, chat_name: str) -> RowInfo:
    """Extract unread count and preview from an allowlisted row (best effort). Residual: a
    row with no badge whose preview starts with a bare number ("3, hi") reads as unread 3."""
    rest = row_name[len(chat_name) :].removeprefix(", ")
    unread = None
    head, sep, tail = rest.partition(", ")
    if _UNREAD.match(head):
        unread = int(head.replace(",", ""))
        rest = tail if sep else ""
    # Drop a "<N> members"-style token (any language) right after the name/unread.
    head, sep, tail = rest.partition(", ")
    if _MEMBER_TOKEN.fullmatch(head):
        rest = tail if sep else ""
        # LINE 26.6 group rows put the badge AFTER the member token:
        # "<name>, <N> members, <unread>, <preview>, <date>" (live shape, 2026-12-20).
        head, sep, tail = rest.partition(", ")
        if unread is None and _UNREAD.match(head):
            unread = int(head.replace(",", ""))
            rest = tail if sep else ""
    m = _ROW_DATE_SUFFIX.match(", " + rest)
    if m:
        rest = m.group("pre").removeprefix(", ")
    preview = rest.strip() or None
    return RowInfo(unread=unread, preview=preview)


MediaKind = Literal["photo", "video", "file", "other"]
# What LINE's UIA exposes for media (plan/022, research/line-uia-tree.md): a placeholder text,
# never the content. Own items are "<kind>[, <file name>]", others' "<sender>, <kind>...".
# English and zh-TW UI verified (zh-TW video not yet); the text can be imitated by a message,
# like time and read.
_MEDIA = (
    ("photo", re.compile(r"(?:^|, )(?:Photos|照片)(?:, .+)?$")),
    ("video", re.compile(r"(?:^|, )Video message(?:, Video .*)?$")),
    ("file", re.compile(r"(?:^|, )(?:Files|檔案), .+$")),
)


def media_kind(text: str) -> MediaKind | None:
    """The media placeholder a message body shows, if any. An empty body is an own sticker
    or another item without text ("other"); others' stickers are not verified."""
    if not text.strip():
        return "other"
    for kind, pattern in _MEDIA:
        if pattern.search(text):
            return kind  # type: ignore[return-value]
    return None


@dataclass(frozen=True)
class Message:
    text: str
    time: str | None
    date: str | None
    read: bool | None = None  # True: an own message LINE marks as read

    @property
    def media(self) -> MediaKind | None:
        return media_kind(self.text)


def parse_messages(items: list[str]) -> list[Message]:
    """Turn message-list item Names into messages, attaching date separators."""
    out: list[Message] = []
    date: str | None = None
    for raw in items:
        if DATE_RE.fullmatch(raw.strip()):
            date = raw.strip()
            continue
        m = _MSG_TIME_SUFFIX.match(raw)
        if m:
            read = True if m.group("read") else None
            out.append(Message(text=m.group("body"), time=m.group("time"), date=date, read=read))
        else:
            out.append(Message(text=raw, time=None, date=date))
    return out
