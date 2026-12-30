"""Settings tray app logic without Tk (plan/006)."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

from accessible_line.config import ConfigStore, Settings
from accessible_line.errors import LineError
from accessible_line.gui import launch, model, single_instance, strings
from accessible_line.schedule import ScheduleStore

SECRET = "Secret Neighbour Group"


@pytest.fixture
def store(tmp_path: Path) -> ConfigStore:
    s = ConfigStore(tmp_path / "config.json")
    s.load()  # writes defaults
    return s


def _agent_widens(store: ConfigStore) -> None:
    """What the server's _save_change does: write as another process would."""
    other = ConfigStore(store.path)
    settings, digest, _ = other.load()
    settings = settings.model_copy(
        update={"send_enabled": True, "agent_changes_to_review": ["x agent: send_enabled enabled"]}
    )
    other.save(settings, digest)


def test_approve_clears_review_and_keeps_form(store: ConfigStore) -> None:
    _agent_widens(store)
    shown = model.load(store)
    new = model.build(shown.settings, {"max_length": 300})
    saved = model.save(store, shown, new, approve=True)
    assert saved.settings.agent_changes_to_review == []
    assert saved.settings.max_length == 300 and saved.settings.send_enabled


def test_plain_save_keeps_review(store: ConfigStore) -> None:
    _agent_widens(store)
    shown = model.load(store)
    saved = model.save(store, shown, model.build(shown.settings, {"max_length": 300}), False)
    assert saved.settings.agent_changes_to_review == ["x agent: send_enabled enabled"]


def test_form_cannot_edit_review_list(store: ConfigStore) -> None:
    _agent_widens(store)
    shown = model.load(store)
    new = model.build(shown.settings, {"agent_changes_to_review": []})
    assert new.agent_changes_to_review == ["x agent: send_enabled enabled"]


def test_change_after_window_loaded_is_never_approved_unseen(store: ConfigStore) -> None:
    shown = model.load(store)  # the user looks at a clean config
    _agent_widens(store)  # an agent widens meanwhile
    with pytest.raises(LineError) as exc:
        model.save(store, shown, shown.settings, approve=True)
    assert exc.value.code == "config_changed_externally"
    assert model.review_count(store) == 1


def test_invalid_values_name_keys(store: ConfigStore) -> None:
    shown = model.load(store)
    with pytest.raises(LineError) as exc:
        model.build(shown.settings, {"max_length": "abc", "rate_limit": {"per_hour": 0}})
    assert exc.value.code == "invalid_setting"
    assert exc.value.detail == "max_length, rate_limit.per_hour"


def test_chats_round_trip(store: ConfigStore) -> None:
    shown = model.load(store)
    chats = [{"name": "Keep Memo", "read": True, "send": True, "group": False}]
    saved = model.save(store, shown, model.build(shown.settings, {"chats": chats}), False)
    assert [c.model_dump() for c in saved.settings.chats] == [
        {**c, "attachments": False} for c in chats
    ]


def test_review_count_on_broken_file(store: ConfigStore) -> None:
    store.path.write_text("{not json", encoding="utf-8")
    assert model.review_count(store) is None


@pytest.mark.parametrize("table", [strings.EN, strings.ZH])
def test_toast_has_only_a_count(table: dict[str, str]) -> None:
    body = table["toast_body"].format(n=2)
    assert "{" not in body and "2" in body
    assert set(strings.EN) == set(strings.ZH)


def test_tray_launch_is_isolated() -> None:
    argv = launch.tray_argv()
    assert Path(argv[0]) == Path(sys.executable).with_name("pythonw.exe")
    assert argv[1:] == ["-I", "-m", "accessible_line.gui.tray", "--background"]


def test_spawn_tray_flags(monkeypatch, tmp_path: Path) -> None:
    calls: list[dict] = []

    def fake_popen(argv, **kw):
        calls.append(kw)
        if kw["creationflags"] & launch.CREATE_BREAKAWAY_FROM_JOB:
            raise PermissionError  # a job that forbids breakaway
        return object()

    monkeypatch.setattr(launch.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(launch, "tray_argv", lambda exe=None: [str(exe or sys.executable), "-I"])
    assert launch.spawn_tray(tmp_path / "cfg")
    assert len(calls) == 2
    for kw in calls:
        assert kw["cwd"] == tmp_path / "cfg"
        assert kw["stdin"] is kw["stdout"] is kw["stderr"] is launch.subprocess.DEVNULL
        assert kw["creationflags"] & launch.DETACHED_PROCESS


def test_server_respects_start_tray(monkeypatch, tmp_path: Path) -> None:
    from accessible_line import server
    from accessible_line.audit import AuditLog

    store = ConfigStore(tmp_path / "config.json")
    store.path.write_text(Settings(start_tray=False).model_dump_json(), encoding="utf-8")
    server.set_app(
        server.App(
            line_mutex=None,
            schedule=ScheduleStore(tmp_path / "s.json"),
            store=store,
            audit=AuditLog(tmp_path / "a.jsonl"),
        )
    )
    started: list[Path] = []
    monkeypatch.setattr(server, "spawn_tray", started.append)
    try:
        server.start_tray()
        assert started == []
        store.path.write_text(Settings().model_dump_json(), encoding="utf-8")
        server.start_tray()
        assert started == [tmp_path]
    finally:
        server.set_app(None)


@pytest.mark.skipif(sys.platform != "win32", reason="named mutex")
def test_single_instance(tmp_path: Path) -> None:
    first = single_instance.acquire(tmp_path / "a.json")
    assert first is not None
    assert single_instance.acquire(tmp_path / "a.json") is None
    assert single_instance.acquire(tmp_path / "b.json") is not None  # other config file
    assert SECRET not in single_instance.mutex_name(tmp_path / SECRET)


def test_single_instance_names_unchanged(tmp_path: Path) -> None:
    """Released trays look each other up by these names (plan/015 moved the helpers)."""
    cfg = tmp_path / "config.json"
    key = hashlib.sha256(str(cfg.resolve()).lower().encode()).hexdigest()[:12]
    assert single_instance.mutex_name(cfg, version="2.4.0") == (
        f"Local\\accessible-line-tray-2.4.0-{key}"
    )
    assert single_instance.mutex_name(cfg, "open", "2.4.0") == (
        f"Local\\accessible-line-open-2.4.0-{key}"
    )


def test_write_then_agent_change_is_stale(store: ConfigStore) -> None:
    shown = model.load(store)
    saved = model.save(store, shown, shown.settings, approve=False)
    _agent_widens(store)  # right after the user's save
    assert model.file_digest(store.path) != saved.digest  # the window's poll flags it
    with pytest.raises(LineError):
        model.save(store, saved, saved.settings, approve=True)


def test_reset_restores_settings_but_keeps_chats_and_review(store: ConfigStore) -> None:
    _agent_widens(store)
    shown = model.load(store)
    custom = model.build(
        shown.settings,
        {"max_length": 300, "hand_back_focus": False, "font_size": "large",
         "chats": [{"name": SECRET, "read": True, "send": True, "group": True}]},
    )  # fmt: skip
    shown = model.save(store, shown, custom, approve=False)
    reset = model.reset(shown.settings)
    assert reset.max_length == Settings().max_length
    assert reset.send_enabled == shown.settings.send_enabled  # a reset never widens
    assert reset.auto_popout == shown.settings.auto_popout
    assert reset.hand_back_focus and reset.font_size == "medium"
    assert reset.chats == shown.settings.chats
    assert reset.agent_changes_to_review == ["x agent: send_enabled enabled"]
    saved = model.save(store, shown, reset, approve=False)
    assert store.load()[0] == saved.settings


def test_reset_over_a_changed_file_is_refused(store: ConfigStore) -> None:
    shown = model.load(store)
    _agent_widens(store)
    with pytest.raises(LineError) as exc:
        model.save(store, shown, model.reset(shown.settings), approve=False)
    assert exc.value.code == "config_changed_externally"


def test_hand_back_focus_is_on_by_default() -> None:
    assert Settings().hand_back_focus is True


def test_spawn_tray_other_env_and_args(monkeypatch, tmp_path: Path) -> None:
    """An update starts the new version's own pythonw, isolated, with --updated."""
    seen: list[list[str]] = []
    exe = tmp_path / "new" / "pythonw.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    monkeypatch.setattr(launch.subprocess, "Popen", lambda argv, **kw: seen.append(argv))
    assert launch.spawn_tray(tmp_path / "cfg", exe, ("--updated",))
    assert seen[0] == [str(exe), "-I", "-m", "accessible_line.gui.tray", "--background",
                       "--updated"]  # fmt: skip


@pytest.mark.skipif(sys.platform != "win32", reason="named mutexes")
def test_running_sees_only_that_versions_tray(tmp_path: Path) -> None:
    from accessible_line import __version__
    from accessible_line.gui import single_instance

    cfg = tmp_path / "config.json"
    assert not single_instance.running(cfg, __version__)
    handle = single_instance.acquire(cfg)
    try:
        assert single_instance.running(cfg, __version__)
        assert not single_instance.running(cfg, "0.0.1")
    finally:
        single_instance._k32().CloseHandle(handle)


def test_every_toast_fits_the_256_char_balloon_limit() -> None:
    from accessible_line.gui import strings

    values = {"n": 99, "v": "10.20.30", "chat": "x" * 60}
    for table in (strings.EN, strings.ZH):
        for key, text in table.items():
            if key.startswith("toast_"):
                assert len(text.format(**values)) < 256, key


def test_a_failing_toast_never_raises() -> None:
    from types import SimpleNamespace

    from accessible_line.gui.tray import balloon

    def boom(*_a: object) -> None:
        raise ValueError("too long")

    balloon(SimpleNamespace(notify=boom), "text")  # logged by type, not raised


@pytest.mark.parametrize(("form", "kept"), [
    ({"read": True}, True),
    ({"read": False}, False),
    ({"read": True, "attachments": False}, False),  # a value in the form wins
])  # fmt: skip
def test_build_keeps_attachments_while_read_is_on(form: dict, kept: bool) -> None:
    """plan/030: the window has no column for it, so a save must not drop it."""
    base = Settings.model_validate({"chats": [{"name": "A", "attachments": True}, {"name": "B"}]})
    new = model.build(base, {"chats": [{"name": "A", **form}, {"name": "B"}, {"name": "C"}]})
    assert [c.attachments for c in new.chats] == [kept, False, False]


READ_X = "2026-12-30T00:00:00+00:00 agent (set_chat_permission): chats[X] read granted"
SEND_X = READ_X.replace("read granted", "send granted")


@pytest.mark.parametrize("before", [[], [{"name": "X", "read": False}]])
def test_the_users_own_read_tick_settles_the_agents_grant(before: list[dict]) -> None:
    other = READ_X.replace("[X]", "[Y]")
    base = Settings.model_validate(
        {"chats": before, "agent_changes_to_review": [READ_X, SEND_X, other]}
    )
    new = model.build(base, {"chats": [{"name": "X", "read": True}]})
    assert new.agent_changes_to_review == [SEND_X, other]


def test_other_edits_keep_a_pending_read_grant() -> None:
    base = Settings.model_validate({"chats": [{"name": "X"}], "agent_changes_to_review": [READ_X]})
    for form in ({"max_length": 300}, {"chats": [{"name": "X", "read": True, "send": True}]},
                 {"chats": [{"name": "X", "read": False}]}, {"chats": []}):  # fmt: skip
        assert model.build(base, form).agent_changes_to_review == [READ_X]
