"""The shared state root and the one-time migration from 2.5.x paths (plan/022)."""

import _winapi
import json
import os
import threading
from pathlib import Path

from accessible_line import audit, config, migrate, paths, schedule, watch
from accessible_line.gui import tray


def _tree(tmp_path: Path) -> tuple[Path, migrate.Sources]:
    base = tmp_path / "profile"
    cache = base / "AppData/Local/Packages" / paths.CLAUDE_PACKAGE / "LocalCache"
    src = migrate.Sources(
        roaming=base / "AppData/Roaming/accessible-line",
        local=base / "AppData/Local/accessible-line",
        virtual_roaming=cache / "Roaming/accessible-line",
        virtual_local=cache / "Local/accessible-line",
        roaming_base=base / "AppData/Roaming",
        local_base=base / "AppData/Local",
    )
    return base / ".accessible-line", src


def _put(folder: Path | None, name: str, data: object) -> Path:
    assert folder is not None
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _get(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def test_paths_live_in_the_state_root(monkeypatch, _fake_profile):
    for env in (paths.ENV_CONFIG, paths.ENV_AUDIT):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setenv("APPDATA", "ignored")
    monkeypatch.setenv("LOCALAPPDATA", "ignored")
    root = _fake_profile / ".accessible-line"
    assert config.default_config_path() == root / "config.json"
    assert audit.default_audit_path() == root / "state" / "audit.jsonl"
    assert schedule.default_schedule_path() == root / "state" / "scheduled.json"
    assert watch.default_watch_path() == root / "state" / "watches.json"
    assert tray.log_dir() == root / "state"
    path = schedule.default_schedule_path()
    assert schedule.scheduler_mutex(path) == schedule.scheduler_mutex(root / "state/scheduled.json")


def test_display_hides_the_username(_fake_profile):
    path = _fake_profile / ".accessible-line" / "config.json"
    assert paths.display(path) == "%USERPROFILE%\\.accessible-line\\config.json"
    assert paths.display(Path("C:/elsewhere/me/config.json")) == "<custom>\\config.json"


def test_real_files_are_moved(tmp_path):
    root, src = _tree(tmp_path)
    _put(src.roaming, "config.json", {"chats": ["a"]})
    _put(src.local, "audit.jsonl", {"event": "x"})
    _put(src.local, "scheduled.json", {"entries": []})
    out = migrate.migrate(root, src)
    assert out == migrate.Outcome(moved=3, deleted=0, kept=0)
    assert not (root / migrate.STASH).exists()
    assert _get(root / "config.json") == {"chats": ["a"]}
    assert (root / "state" / "audit.jsonl").exists()
    assert (root / "state" / "scheduled.json").exists()
    assert not (src.roaming / "config.json").exists()
    assert (root / migrate.MARKER).exists()


def test_virtual_copies_are_deleted_and_the_real_config_wins(tmp_path):
    root, src = _tree(tmp_path)
    _put(src.roaming, "config.json", {"real": True})
    _put(src.virtual_roaming, "config.json", {"real": False})
    _put(src.virtual_roaming, "update.json", {})
    _put(src.virtual_local, "audit.jsonl", {})
    _put(src.virtual_local, "scheduled.json", {})
    out = migrate.migrate(root, src)
    assert out is not None and out.deleted == 4 and out.kept == 0
    assert _get(root / "config.json") == {"real": True}
    assert not any(src.virtual_roaming.iterdir()) and not any(src.virtual_local.iterdir())


def test_only_a_virtual_config_is_kept_as_the_config(tmp_path):
    root, src = _tree(tmp_path)
    _put(src.virtual_roaming, "config.json", {"only": "virtual"})
    migrate.migrate(root, src)
    assert _get(root / "config.json") == {"only": "virtual"}
    assert not (src.virtual_roaming / "config.json").exists()


def test_a_corrupt_virtual_config_is_not_used(tmp_path):
    root, src = _tree(tmp_path)
    assert src.virtual_roaming is not None
    src.virtual_roaming.mkdir(parents=True)
    (src.virtual_roaming / "config.json").write_text("{nope", encoding="utf-8")
    migrate.migrate(root, src)
    assert not (root / "config.json").exists()


def test_runs_once(tmp_path):
    root, src = _tree(tmp_path)
    _put(src.roaming, "config.json", {"first": True})
    assert migrate.migrate(root, src) is not None
    path = _put(src.roaming, "config.json", {"second": True})  # a 2.5.x server wrote it again
    marker = (root / migrate.MARKER).stat().st_mtime
    os.utime(path, (marker + 5, marker + 5))
    assert migrate.migrate(root, src) is None
    assert _get(root / "config.json") == {"first": True}
    assert (src.roaming / "config.json").exists()  # never deleted after the marker
    assert migrate.legacy_present(root, src)


def test_an_existing_target_wins(tmp_path):
    root, src = _tree(tmp_path)
    _put(root, "config.json", {"new": True})
    _put(src.roaming, "config.json", {"old": True})
    out = migrate.migrate(root, src)
    assert out is not None and out.kept == 0
    assert _get(root / "config.json") == {"new": True}


def test_concurrent_migrators_move_each_file_once(tmp_path):
    root, src = _tree(tmp_path)
    _put(src.roaming, "config.json", {"chats": ["a"]})
    for name in migrate.LOCAL_FILES:
        _put(src.local, name, {})
    results: list[migrate.Outcome | None] = []
    threads = [
        threading.Thread(target=lambda: results.append(migrate.migrate(root, src)))
        for _ in range(4)
    ]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    done = [r for r in results if r is not None]
    assert len(done) == 1 and done[0].moved == 1 + len(migrate.LOCAL_FILES)
    assert _get(root / "config.json") == {"chats": ["a"]}


def test_a_junction_is_never_followed(tmp_path):
    root, src = _tree(tmp_path)
    outside = tmp_path / "outside"
    _put(outside, "config.json", {"victim": True})
    assert src.virtual_roaming is not None
    src.virtual_roaming.parent.mkdir(parents=True)
    _winapi.CreateJunction(str(outside), str(src.virtual_roaming))
    out = migrate.migrate(root, src)
    assert out is not None and out.kept == 1 and out.deleted == 0
    assert (outside / "config.json").exists()
    assert not (root / migrate.MARKER).exists()  # retried at the next start


def test_run_does_nothing_when_overridden(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.ENV_CONFIG, str(tmp_path / "config.json"))
    called = []
    monkeypatch.setattr(migrate, "migrate", lambda *a: called.append(a))
    assert migrate.run() is None and not called


def test_legacy_present_needs_settings_and_a_change_after_the_marker(tmp_path):
    root, src = _tree(tmp_path)
    assert migrate.migrate(root, src) is not None
    marker = (root / migrate.MARKER).stat().st_mtime
    default = _put(src.virtual_roaming, "config.json", config.dump(config.Settings()))
    os.utime(default, (marker + 5, marker + 5))
    assert not migrate.legacy_present(root, src)  # a 2.5.x server recreated a default
    old = _put(src.roaming, "config.json", {"chats": ["a"]})
    os.utime(old, (marker - 5, marker - 5))
    assert not migrate.legacy_present(root, src)  # left behind before the migration
    os.utime(old, (marker + 5, marker + 5))
    assert migrate.legacy_present(root, src)


def test_a_failed_virtual_delete_waits_before_moving_real_files(monkeypatch, tmp_path):
    root, src = _tree(tmp_path)
    _put(src.roaming, "config.json", {"real": True})
    _put(src.virtual_roaming, "config.json", {"real": False})
    real_unlink = Path.unlink

    def busy(self, *a, **k):
        if "LocalCache" in str(self):
            raise PermissionError("in use")
        return real_unlink(self, *a, **k)

    monkeypatch.setattr(Path, "unlink", busy)
    out = migrate.migrate(root, src)
    assert out is not None and out.kept == 1
    assert not (root / "config.json").exists() and not (root / migrate.MARKER).exists()
    monkeypatch.setattr(Path, "unlink", real_unlink)
    migrate.migrate(root, src)
    assert _get(root / "config.json") == {"real": True}


def test_a_default_config_written_early_is_replaced(tmp_path):
    root, src = _tree(tmp_path)
    _put(root, "config.json", config.dump(config.Settings()))  # ConfigStore.load ran first
    _put(src.roaming, "config.json", {"chats": ["a"]})
    migrate.migrate(root, src)
    assert _get(root / "config.json") == {"chats": ["a"]}


def test_a_busy_tray_log_does_not_block_the_marker(monkeypatch, tmp_path):
    root, src = _tree(tmp_path)
    _put(src.local, "tray.log", {})
    real_unlink = Path.unlink

    def busy(self, *a, **k):
        if self.name == "tray.log":
            raise PermissionError("in use")
        return real_unlink(self, *a, **k)

    monkeypatch.setattr(Path, "unlink", busy)
    out = migrate.migrate(root, src)
    assert out is not None and out.kept == 0 and (root / migrate.MARKER).exists()


def test_a_schedule_that_cannot_be_removed_is_not_copied(monkeypatch, tmp_path):
    root, src = _tree(tmp_path)
    _put(src.local, "scheduled.json", {"entries": []})
    real_unlink = Path.unlink

    def busy(self, *a, **k):
        if self.name == "scheduled.json" and self.parent.name == "accessible-line":
            raise PermissionError("in use")
        return real_unlink(self, *a, **k)

    monkeypatch.setattr(Path, "unlink", busy)
    out = migrate.migrate(root, src)
    assert out is not None and out.kept == 1
    assert not (root / "state" / "scheduled.json").exists()  # never in two places


def test_nothing_reaches_the_real_profile(_fake_profile):
    src = migrate.default_sources()
    for folder in (src.roaming, src.local, src.virtual_roaming, src.virtual_local):
        assert folder is not None and _fake_profile in folder.parents


def test_get_status_warns_about_a_legacy_config(monkeypatch):
    from accessible_line import server

    for env in (paths.ENV_CONFIG, paths.ENV_AUDIT):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setattr(migrate, "legacy_present", lambda _root, _src: True)
    assert server._config_warning() == "legacy_config_present"
    monkeypatch.setattr(migrate, "legacy_present", lambda _root, _src: False)
    assert server._config_warning() is None
