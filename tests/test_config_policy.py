import json

import pytest

from accessible_line import policy
from accessible_line.config import ChatRule, ConfigStore, Settings, apply_updates, diff
from accessible_line.errors import LineError


def test_missing_config_created_with_safe_defaults(tmp_path):
    store = ConfigStore(tmp_path / "c" / "config.json")
    s, _, external = store.load()
    assert (
        s.send_enabled is True
        and s.auto_popout is True
        and s.chats == []
        and s.rate_limit.per_hour == 30
    )
    assert not external
    assert json.loads(store.path.read_text())["send_enabled"] is True


def test_invalid_config_names_key_not_value(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"send_enabled": "maybe", "bogus": 1}))
    with pytest.raises(LineError) as e:
        ConfigStore(p).load()
    assert e.value.code == "config_invalid"
    assert "bogus" in e.value.detail and "maybe" not in e.value.detail


def test_external_change_detected_and_save_refused(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    s, digest, _ = store.load()
    store.path.write_text(json.dumps({"send_enabled": True}))
    with pytest.raises(LineError) as e:
        store.save(s, digest)
    assert e.value.code == "config_changed_externally"
    _, _, external = store.load()
    assert external


def test_apply_updates_closed_keys():
    s = Settings()
    s2 = apply_updates(s, {"rate_limit": {"per_hour": 40}, "send_enabled": True})
    assert s2.rate_limit.per_hour == 40 and s2.send_enabled
    s3 = apply_updates(s, {"rate_limit.min_interval_sec": 1})
    assert s3.rate_limit.min_interval_sec == 1
    for bad in ({"chats": []}, {"agent_changes_to_review": []}, {"nope": 1}):
        with pytest.raises(LineError):
            apply_updates(s, bad)
    with pytest.raises(LineError):
        apply_updates(s, {"max_length": -5})


def test_diff_and_widening():
    before = Settings(send_enabled=False)
    after = apply_updates(before, {"send_enabled": True, "rate_limit": {"per_hour": 10}})
    after = after.model_copy(
        update={"chats": [*after.chats, *Settings(chats=[{"name": "A"}]).chats]}
    )
    d = diff(before, after)
    assert d["send_enabled"] == {"before": False, "after": True}
    assert d["chats[A]"] == {
        "before": None,
        "after": {"read": True, "send": False, "group": False, "attachments": False},
    }
    widened = policy.widening_changes(d)
    assert "send_enabled enabled" in widened
    assert "chats[A] read granted" in widened
    assert not any("per_hour" in w for w in widened)  # lowering a limit is not widening


def test_require_read():
    s = Settings(chats=[{"name": "A"}, {"name": "B", "read": False}])
    assert policy.require_read(s, "A").name == "A"
    for name in ("B", "C"):
        with pytest.raises(LineError) as e:
            policy.require_read(s, name)
        assert e.value.code == "not_allowed"


def test_granting_group_is_a_widening_change():
    before = Settings(chats=[{"name": "A"}])
    after = Settings(chats=[{"name": "A", "group": True}])
    assert policy.widening_changes(diff(before, after)) == ["chats[A] group granted"]


def test_mention_check_runs_on_the_prefixed_text():
    final = policy.final_text(Settings(message_prefix="[bot] "), "@Mom")
    with pytest.raises(LineError) as e:  # the prefix's trailing space precedes the "@"
        policy.require_no_mention(final, group=True)
    assert e.value.code == "mention_text"
    policy.require_no_mention(final, group=False)  # 1:1 chats have no mention list
    policy.require_no_mention(policy.final_text(Settings(message_prefix="[bot]"), "@x"), True)


def test_config_stays_readable_by_the_last_release() -> None:
    """Mixed versions (plan/014): after an update, servers of the last release keep running
    on the same config.json, and their Settings forbid unknown keys. Everything this version
    writes must be a key the last release reads. A new field needs one release that only
    reads it (tolerantly) first; then update this fixture."""
    import json
    from pathlib import Path

    from accessible_line.config import ChatRule, Settings, dump

    released = json.loads(
        (Path(__file__).parent / "fixtures" / "settings_keys_released.json").read_text()
    )
    written = dump(Settings(chats=[ChatRule(name="x")]))
    assert set(written) <= set(released["keys"])
    assert set(written["rate_limit"]) <= set(released["nested"]["rate_limit"])
    assert set(written["chats"][0]) <= set(released["nested"]["chats"])


def test_redact_messages_is_saved_only_while_off(tmp_path) -> None:
    """plan/016, plan/021: a saved default config has no redact_messages key (older servers
    forbid it); a false is honoured and kept on save."""
    import json

    from accessible_line.config import ConfigStore, Settings

    store = ConfigStore(tmp_path / "config.json")
    settings, digest, _ = store.load()  # writes the defaults
    assert settings.redact_messages is True
    assert "redact_messages" not in json.loads(store.path.read_text(encoding="utf-8"))
    store.save(settings.model_copy(update={"send_enabled": True}), digest)
    assert "redact_messages" not in json.loads(store.path.read_text(encoding="utf-8"))

    data = json.loads(store.path.read_text(encoding="utf-8"))
    store.path.write_text(json.dumps({**data, "redact_messages": False}), encoding="utf-8")
    settings, digest, _ = store.load()
    assert settings.redact_messages is False
    store.save(settings.model_copy(update={"send_enabled": False}), digest)
    assert json.loads(store.path.read_text(encoding="utf-8"))["redact_messages"] is False
    assert Settings.model_validate(json.loads(store.path.read_text())).redact_messages is False


def test_redact_messages_is_human_only_and_turning_it_off_widens() -> None:
    with pytest.raises(LineError) as e:
        apply_updates(Settings(), {"redact_messages": False})
    assert e.value.code == "invalid_setting"
    off = Settings(redact_messages=False)
    assert policy.widening_changes(diff(Settings(), off)) == ["redact_messages disabled"]
    assert policy.widening_changes(diff(off, Settings())) == []


def test_attachments_is_saved_only_while_true(tmp_path) -> None:
    """plan/030: older servers forbid the key inside `chats[]`; a true is kept on save."""
    store = ConfigStore(tmp_path / "config.json")
    _, digest, _ = store.load()
    chats = [ChatRule(name="A"), ChatRule(name="B", attachments=True)]
    store.save(Settings(chats=chats), digest)
    saved = json.loads(store.path.read_text(encoding="utf-8"))["chats"]
    assert "attachments" not in saved[0]
    assert saved[1]["attachments"] is True
    assert store.load()[0].chats == chats


def test_attachments_shows_in_the_diff_and_no_setting_change_reaches_it() -> None:
    on = Settings(chats=[ChatRule(name="A", attachments=True)])
    off = Settings(chats=[ChatRule(name="A")])
    change = diff(on, off)["chats[A]"]
    assert (change["before"]["attachments"], change["after"]["attachments"]) == (True, False)
    with pytest.raises(LineError):
        apply_updates(off, {"chats": [{"name": "A", "attachments": True}]})


def _entry(change: str) -> str:
    return f"2026-12-30T00:00:00+00:00 agent (set_chat_permission): {change}"


def test_read_pending_matches_only_the_exact_chat():
    tricky = "A] read granted"
    s = Settings(
        chats=[ChatRule(name="A"), ChatRule(name=tricky), ChatRule(name="B\nC")],
        agent_changes_to_review=[
            _entry(f"chats[{tricky}] read granted"),
            _entry("chats[A] send granted"),
            _entry("chats[B\nC] read granted"),
        ],
    )
    assert policy.require_read(s, "A").name == "A"
    for name in (tricky, "B\nC"):
        with pytest.raises(LineError) as e:
            policy.require_read(s, name)
        assert e.value.code == "read_pending_review"
