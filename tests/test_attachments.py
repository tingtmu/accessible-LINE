"""Viewing Attachments (plan/030): numbering, capture, scrolling, permission, privacy."""

from __future__ import annotations

import base64
import io
import json
import logging

import anyio
import pytest
from mcp import Client
from PIL import Image

from accessible_line import capture, line_ui, parsing, policy, server
from accessible_line.audit import AuditLog
from accessible_line.config import ChatRule, ConfigStore, Settings
from accessible_line.errors import LineError
from accessible_line.schedule import ScheduleStore
from tests.fakes import (
    CLIENT_RECT,
    LINE_PID,
    LIST_RECT,
    MAIN_HWND,
    SECRET_CHAT,
    FakeLine,
    row_color,
)

MEMO = "Keep Memo"
PHOTO = "Photos, cat.jpg, 9:00 PM"
STICKER = "Alice, , 9:01 AM"
REPLY = "A reply to Bob's message. Bob's original message: hi. Reply: ., 7:35 PM, "


@pytest.fixture(autouse=True)
def no_paint_wait(monkeypatch):
    monkeypatch.setattr(line_ui, "PAINT_WAIT", 0)
    monkeypatch.setattr(line_ui, "IDLE_WAIT", 0.2)


def memo(*items: str, after: int = 0) -> FakeLine:
    """Keep Memo popped out with `items`, then `after` text messages (10 rows are visible)."""
    fake = FakeLine()
    fake.popped = [MEMO]
    fake.chats[MEMO] = [*items, *(f"text {i}, 9:{i:02d} PM" for i in range(after))]
    return fake


def view(fake: FakeLine, number: int = 1, **kw) -> line_ui.Attachment:
    return fake.ui().view_attachment(MEMO, number, **kw)


def code(fake: FakeLine, number: int = 1, **kw) -> str:
    with pytest.raises(LineError) as e:
        view(fake, number, **kw)
    return e.value.code


def picture(shot: capture.Shot) -> Image.Image:
    im = Image.open(io.BytesIO(shot.png))
    assert im.format == "PNG" and im.size == (shot.width, shot.height)
    return im


def assert_shows(got: line_ui.Attachment, name: str) -> None:
    im = picture(got.shot)
    colors = {c for _, c in im.getcolors()} - {(0, 0, 0)}
    assert colors == {row_color(name)}  # that row and no other


# -- what counts, and its number ------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        (PHOTO, "photo"),
        ("Alice, Photos, 9:12 AM", "photo"),
        ("照片, a.jpg, 下午 9:00", "photo"),
        ("Alice, Video message, Video duration 12 seconds, 9:13 AM", "video"),
        ("Video message, Video duration 5 seconds, a.mp4, 5:36 PM", "video"),
        (", 5:51 PM, Read 1", "sticker"),
        (STICKER, "sticker"),
        ("Files, notes.md, 5:48 PM", None),
        ("Files, a, Photos, b.pdf, 5:48 PM", None),  # a file name that looks like a photo
        ("檔案, 照片, 下午 9:00", None),
        (REPLY, None),  # its image would show the quoted message
        (
            "A reply from Bob to Al's message. Al's original message: hi. Reply: x, Photos, 7:35 PM",
            None,
        ),
        # Replies in the zh-TW UI (live wording, 2026-12-30): own unread, own read, someone else's
        ("回覆Bob的訊息。Bob的原始訊息：hi。回覆內容：a, 照片, b。, 下午 7:35, ", None),
        ("回覆Bob的訊息。Bob的原始訊息：hi。回覆內容：a, 照片, b。, 下午 7:35, 已讀 1", None),
        ("Al回覆Bob的訊息。Bob的原始訊息：hi。回覆內容：a, 照片, b。, 下午 7:35", None),
        ("hello, 9:00 PM", None),
        ("Photos, my password is hunter22, 9:00 PM", None),  # an image would bypass redaction
        ("", None),  # no time: not a message LINE names like this
    ],
)
def test_what_is_an_attachment(name: str, kind: str | None) -> None:
    (m,) = parsing.parse_messages([name])
    assert parsing.attachment_kind(m) == kind
    assert m.attachment == (1 if kind else None)


def test_numbers_count_from_the_newest_over_everything_loaded() -> None:
    fake = memo(PHOTO, "Files, a.pdf, 9:01 PM", STICKER, "hi, 9:02 PM", ", 9:03 PM")
    ui = fake.ui()
    out = ui.read(MEMO, 4, allow_switch=False, attachments=True)
    assert [m.attachment_number for m in out.messages] == [None, 2, None, 1]
    out = ui.read(MEMO, 10, allow_switch=False)  # without the permission
    assert {m.attachment_number for m in out.messages} == {None}


# -- capture ----------------------------------------------------------------------------


def test_in_view_posts_nothing() -> None:
    fake = memo("a, 9:00 PM", PHOTO, STICKER, "b, 9:02 PM")
    got = view(fake, 2)
    assert_shows(got, PHOTO)
    assert (got.kind, got.scrolled, got.clipped, got.shot.height) == ("photo", False, False, 10)
    assert fake.poster.log == [] and fake.captures == [10]
    assert_shows(view(fake, 1), STICKER)


def test_in_view_works_while_line_is_in_front_and_the_mouse_moves() -> None:
    fake = memo(PHOTO)
    fake.fg_pid = LINE_PID
    fake.on_input_poll = lambda: setattr(fake, "input_time", fake.input_time + 1)
    fake.idle_ms = 0
    assert_shows(view(fake), PHOTO)


def test_scrolls_to_it_and_back() -> None:
    fake = memo("x, 8:00 PM", PHOTO, after=30)
    got = view(fake)
    assert_shows(got, PHOTO)
    assert got.scrolled and not got.clipped
    assert fake.scroll[MEMO] == 0


def test_a_row_taller_than_the_list_is_clipped() -> None:
    fake = memo("x, 8:00 PM", PHOTO, after=3)
    fake.item_h = 150  # the list is 100 high
    got = view(fake)
    assert_shows(got, PHOTO)
    assert got.clipped and got.shot.height < 150
    assert fake.scroll[MEMO] == 0


def test_a_scroll_that_steps_over_the_exact_place_still_ends() -> None:
    fake = memo("x, 8:00 PM", PHOTO, after=3)
    fake.item_h = 95  # never both the top and the bottom in view
    got = view(fake)
    assert_shows(got, PHOTO)
    assert fake.scroll[MEMO] == 0


def test_not_scrolled_when_the_user_scrolled_up_or_a_window_overlaps() -> None:
    fake = memo(PHOTO, after=30)
    fake.scroll[MEMO] = 3
    assert code(fake) == "attachment_not_in_view"
    assert fake.scroll[MEMO] == 3 and fake.poster.log == []
    fake.scroll[MEMO] = 0
    fake.root_at = MAIN_HWND
    assert code(fake) == "attachment_not_in_view"
    assert fake.poster.log == [] and fake.captures == []


def test_user_input_during_the_scroll_stops_it() -> None:
    fake = memo(PHOTO, after=30)
    fake.fg_pid = LINE_PID

    def typing() -> None:
        if fake.wheel_total > 3:
            fake.input_time += 1

    fake.on_input_poll = typing
    assert code(fake) == "line_in_use"
    assert fake.captures == [] and fake.scroll[MEMO] == 0


def test_a_message_that_arrives_during_the_capture_means_a_retry() -> None:
    fake = memo("a, 9:00 PM", PHOTO)

    def arrive() -> None:
        if len(fake.captures) == 1:
            fake.chats[MEMO].append("new, 9:05 PM")

    fake.on_capture = arrive
    assert_shows(view(fake), PHOTO)
    assert len(fake.captures) == 2


def test_the_row_must_still_be_the_message_that_was_checked() -> None:
    fake = memo("a, 9:00 PM", PHOTO, after=30)
    ui = fake.ui()
    scroll_to = ui._scroll_to

    def changed(win, lst, row, *rest) -> None:
        scroll_to(win, lst, row, *rest)
        fake.chats[MEMO][1] = row.name = "my password is hunter22, 9:00 PM"

    ui._scroll_to = changed  # type: ignore[method-assign]
    with pytest.raises(LineError) as e:
        ui.view_attachment(MEMO, 1)
    assert e.value.code == "attachment_not_found" and fake.scroll[MEMO] == 0


@pytest.mark.parametrize("during", ["scroll", "capture"])
def test_a_message_that_arrives_while_scrolled_up_gives_no_image(during: str) -> None:
    """LINE may show it in a banner over the row."""
    fake = memo("a, 9:00 PM", PHOTO, after=30)

    def arrive() -> None:
        if "new, 9:59 PM" not in fake.chats[MEMO]:
            fake.chats[MEMO].append("new, 9:59 PM")

    if during == "capture":
        fake.on_capture = arrive
    else:
        wheel = fake.poster.wheel

        def wheel_then_arrive(*args) -> None:
            wheel(*args)
            if fake.wheel_total > 3:
                arrive()

        fake.poster.wheel = wheel_then_arrive  # type: ignore[method-assign]
    assert code(fake) == "capture_failed"
    assert fake.scroll[MEMO] == 0


def test_a_row_that_moves_during_the_paint_wait_is_retried(monkeypatch) -> None:
    fake = memo("a, 9:00 PM", PHOTO, "b, 9:02 PM")
    old: list[Image.Image] = []

    def stale_then_live(hwnd: int) -> Image.Image:
        return old.pop() if old else fake.capture(hwnd)

    def sleep(seconds: float) -> None:
        if seconds == 0.25 and len(fake.chats[MEMO]) == 3:  # the list moves, the pixels lag
            old.append(fake.capture(10))
            fake.chats[MEMO].append("c, 9:03 PM")

    monkeypatch.setattr(line_ui, "PAINT_WAIT", 0.25)
    monkeypatch.setattr(line_ui.time, "sleep", sleep)
    ui = fake.ui()
    ui._grab = stale_then_live
    assert_shows(ui.view_attachment(MEMO, 1), PHOTO)


@pytest.mark.parametrize("per_notch", [1, 3, 8])
def test_the_size_of_a_notch_is_measured(per_notch: int, monkeypatch) -> None:
    monkeypatch.setattr(line_ui, "NOTCH_PX", 5)  # far too low: a burst would go way past
    fake = memo("a, 9:00 PM", PHOTO, after=150)
    fake.items_per_notch = per_notch
    assert_shows(view(fake), PHOTO)
    assert fake.poster.log.count("wheel") > 1 and fake.scroll[MEMO] == 0


def test_a_failed_grab_is_capture_failed() -> None:
    fake = memo(PHOTO)

    def gone() -> None:
        raise OSError

    fake.on_capture = gone
    assert code(fake) == "capture_failed"


def test_gives_up_when_it_keeps_changing_or_is_blank() -> None:
    fake = memo(PHOTO)
    fake.on_capture = lambda: fake.chats[MEMO].append(f"new {len(fake.captures)}, 9:05 PM")
    assert code(fake) == "capture_failed"
    assert len(fake.captures) == line_ui.CAPTURE_TRIES
    fake = memo(PHOTO)
    fake.blank = True
    assert code(fake) == "capture_failed"


def test_the_window_shows_another_chat_after_the_capture(monkeypatch) -> None:
    fake = memo(PHOTO)
    fake.on_capture = lambda: monkeypatch.setattr(line_ui, "shows_chat", lambda *_: False)
    assert code(fake) == "capture_failed"  # never an image


def test_a_size_that_does_not_match_the_window_is_refused() -> None:
    fake = memo(PHOTO)
    left, top, right, bottom = CLIENT_RECT
    fake.client = (left, top, right + 200, bottom)
    assert code(fake) == "ui_not_recognized"


def test_cut_refuses_a_list_outside_the_window() -> None:
    im = Image.new("RGB", (100, 100))
    with pytest.raises(LineError):
        capture.cut(im, (0, 0, 100, 100), (0, 0, 100, 120), (0, 0, 100, 50))
    assert capture.cut(im, (0, 0, 100, 100), (0, 0, 100, 100), (0, 200, 100, 250)) is None


def test_cut_allows_for_rounding_at_the_window_edge() -> None:
    """Live at 150 %: a list reported 1 px left of the window it is in."""
    im = Image.new("RGB", (100, 100), "red")
    im.putpixel((0, 20), (0, 0, 255))
    shot = capture.cut(im, (50, 0, 150, 100), (49, 10, 149, 90), (49, 20, 149, 40))
    assert shot is not None and (shot.width, shot.height) == (99, 20)
    assert picture(shot).getpixel((0, 0)) == (0, 0, 255)  # cut at the window, no black edge


@pytest.mark.parametrize("number", [0, -1, 2, 99])
def test_unknown_number(number: int) -> None:
    assert code(memo(PHOTO), number) == "attachment_not_found"


# -- popped-out windows only --------------------------------------------------------------


def test_the_main_window_is_never_captured() -> None:
    fake = memo(PHOTO)
    fake.popped = []
    assert code(fake) == "chat_not_popped_out"  # not open at all
    fake.open_chat = MEMO
    assert code(fake) == "chat_not_popped_out"  # shown in the main window
    assert fake.captures == [] and fake.invoked == []


def test_a_chat_in_the_main_window_is_popped_out_first() -> None:
    fake = memo(PHOTO)
    fake.popped, fake.open_chat = [], MEMO
    got = view(fake, allow_popout=True)
    assert_shows(got, PHOTO)
    assert got.source == "popped_out_now" and fake.captures == [10]


# -- permission -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        (None, "not_allowed"),
        ({"read": False, "attachments": True}, "not_allowed"),
        ({"read": True}, "attachments_not_allowed"),
        ({"read": True, "attachments": True}, None),
    ],
)
def test_require_attachments(rule: dict | None, expected: str | None) -> None:
    s = Settings(chats=[ChatRule(name="A", **rule)] if rule else [])
    if expected is None:
        assert policy.require_attachments(s, "A").name == "A"
        return
    with pytest.raises(LineError) as e:
        policy.require_attachments(s, "A")
    assert e.value.code == expected


# -- the tool ---------------------------------------------------------------------------------


@pytest.fixture
def env(tmp_path):
    fake = memo("a, 9:00 PM", "Photos, holiday.jpg, 9:00 PM", "b, 9:02 PM")
    store = ConfigStore(tmp_path / "config.json")
    chats = [{"name": MEMO, "attachments": True}, {"name": "Family"}]
    store.path.write_text(
        json.dumps({"start_tray": False, "auto_popout": False, "chats": chats}), encoding="utf-8"
    )
    app = server.App(
        line_mutex=None,
        schedule=ScheduleStore(tmp_path / "scheduled.json"),
        store=store,
        audit=AuditLog(tmp_path / "audit.jsonl"),
        ui_call=lambda fn: fn(fake.ui()),
    )
    server.set_app(app)
    yield fake, app, tmp_path
    server.set_app(None)


def call(name: str, args: dict):
    async def go():
        async with Client(server.mcp) as client:
            return await client.call_tool(name, args)

    return anyio.run(go)


def test_the_result_is_one_text_and_one_image_block(env, caplog) -> None:
    _fake, app, tmp_path = env
    files = {p.name for p in tmp_path.iterdir()}
    with caplog.at_level(logging.DEBUG):
        r = call("view_attachment", {"chat_name": MEMO})
    assert not r.is_error and r.structured_content is None  # each agent would drop a block
    text, image = r.content
    info = json.loads(text.text)
    assert info["kind"] == "photo" and info["untrusted_text"] == "Photos, holiday.jpg"
    assert (info["clipped"], info["scrolled"]) == (False, False) and "untrusted" in info["note"]
    assert image.mime_type == "image/png"
    data = base64.b64decode(image.data)
    assert Image.open(io.BytesIO(data)).size == (info["width"], info["height"])

    (entry,) = [e for e in app.audit.entries() if e["event"] == "view_attachment"]
    assert set(entry) == {
        "ts", "event", "actor", "tool", "chat", "source", "kind", "scrolled", "clipped",
    }  # fmt: skip
    assert {p.name for p in tmp_path.iterdir()} - files <= {"audit.jsonl"}  # no image on disk
    assert "holiday" not in caplog.text and image.data[:40] not in caplog.text
    assert "holiday" not in app.audit.path.read_text(encoding="utf-8")


def test_the_image_stays_out_of_reprs() -> None:
    got = view(memo(PHOTO))
    assert "PNG" not in repr(got) and "cat.jpg" not in repr(got)


def test_refusals_come_before_any_ui_call(env) -> None:
    fake, app, _ = env
    app._ui_call = lambda fn: pytest.fail("the UI was touched")
    for chat, expected in [("Family", "attachments_not_allowed"), (SECRET_CHAT, "not_allowed")]:
        r = call("view_attachment", {"chat_name": chat})
        assert r.is_error and r.content[0].text.count(expected)
    assert fake.captures == []


def test_no_image_when_the_audit_log_cannot_be_written(env, monkeypatch) -> None:
    _, app, _ = env

    def refuse(*_a, **_k):
        raise TimeoutError

    monkeypatch.setattr(app.audit, "record", refuse)
    r = call("view_attachment", {"chat_name": MEMO})
    assert r.is_error and [c.type for c in r.content] == ["text"]
    assert "internal_error" in r.content[0].text


def test_read_messages_and_the_chat_list_follow_the_permission(env) -> None:
    out = server.read_messages(MEMO)
    assert [m.attachment_number for m in out.messages] == [None, 1, None]
    perms = {c.name: c.permissions.attachments for c in server.list_allowed_chats().chats}
    assert perms == {MEMO: True, "Family": False}


def test_the_list_rect_lies_in_the_fake_window() -> None:
    assert CLIENT_RECT[0] < LIST_RECT[0] and LIST_RECT[3] < CLIENT_RECT[3]
