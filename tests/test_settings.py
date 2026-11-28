import json
import os

import pytest
from PyQt6.QtCore import QEventLoop, QSettings, QTimer

from core.settings import (DEFAULTS, Settings, coerce, format_title_list,
                           parse_title_list)


def make_store(tmp_path, name="wasp.ini"):
    return QSettings(os.path.join(tmp_path, name), QSettings.Format.IniFormat)


@pytest.fixture
def settings(tmp_path):
    return Settings(make_store(tmp_path))


# --- bool coercion ---------------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    (True, True),
    (False, False),
    ("true", True),
    ("TRUE", True),
    ("True", True),
    ("1", True),
    ("yes", True),
    ("Yes", True),
    (" yes ", True),
    ("false", False),
    ("FALSE", False),
    ("False", False),
    ("0", False),
    ("no", False),
    ("NO", False),
    ("", False),
    (1, True),
    (0, False),
])
def test_bool_coercion_matrix(raw, expected):
    result = coerce("click_enabled", raw)
    assert result is expected


@pytest.mark.parametrize("raw", ["maybe", "on", "2", 2, -1, 0.5, 1.0, None, [], object()])
def test_bool_rejects_garbage(raw):
    with pytest.raises(ValueError, match="click_enabled"):
        coerce("click_enabled", raw)


def test_set_false_string_stores_false(settings):
    assert settings["click_enabled"] is True
    settings.set("click_enabled", "false")
    assert settings["click_enabled"] is False


def test_set_invalid_bool_leaves_value_untouched(settings):
    changes = []
    settings.changed.connect(lambda k, v: changes.append((k, v)))
    with pytest.raises(ValueError):
        settings.set("click_enabled", "nope")
    assert settings["click_enabled"] is True
    assert changes == []


# --- numeric coercion ------------------------------------------------------

@pytest.mark.parametrize("key, raw, expected", [
    ("click_fixed", 7, 7),
    ("click_fixed", "7", 7),
    ("click_fixed", " 12 ", 12),
    ("click_fixed", 3.0, 3),
    ("click_fixed", "4.0", 4),
    ("move_speed", 2.5, 2.5),
    ("move_speed", "2.5", 2.5),
    ("move_speed", 3, 3.0),
])
def test_numeric_coercion(key, raw, expected):
    result = coerce(key, raw)
    assert result == expected
    assert type(result) is type(DEFAULTS[key])


@pytest.mark.parametrize("key, raw", [
    ("click_fixed", "abc"),
    ("click_fixed", ""),
    ("click_fixed", None),
    ("click_fixed", 2.7),
    ("click_fixed", "2.5"),
    ("click_fixed", float("nan")),
    ("click_fixed", float("inf")),
    ("click_fixed", True),
    ("click_fixed", []),
    ("move_speed", "fast"),
    ("move_speed", None),
    ("move_speed", False),
    ("move_speed", {}),
])
def test_numeric_guards_raise_clear_error(key, raw):
    with pytest.raises(ValueError, match=key):
        coerce(key, raw)


def test_set_invalid_number_leaves_value_untouched(settings):
    with pytest.raises(ValueError):
        settings.set("move_speed", "fast")
    with pytest.raises(ValueError):
        settings.set("click_fixed", "x")
    assert settings["move_speed"] == DEFAULTS["move_speed"]
    assert settings["click_fixed"] == DEFAULTS["click_fixed"]


# --- str keys --------------------------------------------------------------

def test_str_keys_unchanged(settings):
    settings.set("hotkey_panic", "F10")
    assert settings["hotkey_panic"] == "F10"
    settings.set("hotkey_panic", "")
    assert settings["hotkey_panic"] == ""
    assert coerce("keyboard_key", 5) == "5"


def test_unknown_key_raises_keyerror(settings):
    with pytest.raises(KeyError):
        settings.set("does_not_exist", 1)


# --- signal + persistence --------------------------------------------------

def test_changed_signal_fires_once_per_real_change(settings):
    changes = []
    settings.changed.connect(lambda k, v: changes.append((k, v)))
    settings.set("click_enabled", "false")
    settings.set("click_enabled", False)   # same value, no signal
    settings.set("click_enabled", "no")    # same value, no signal
    settings.set("click_fixed", "9")
    settings.set("click_fixed", 9)         # same value, no signal
    settings.set("move_speed", "1.5")
    assert changes == [
        ("click_enabled", False),
        ("click_fixed", 9),
        ("move_speed", 1.5),
    ]
    assert type(changes[0][1]) is bool
    assert type(changes[1][1]) is int
    assert type(changes[2][1]) is float


def test_roundtrip_persistence(tmp_path):
    s = Settings(make_store(tmp_path))
    s.set("click_enabled", "false")
    s.set("keyboard_enabled", "YES")
    s.set("click_fixed", "8")
    s.set("move_speed", "3.5")
    s.set("hotkey_panic", "F10")
    s.save()

    again = Settings(make_store(tmp_path))
    assert again["click_enabled"] is False
    assert again["keyboard_enabled"] is True
    assert again["click_fixed"] == 8
    assert again["move_speed"] == 3.5
    assert again["hotkey_panic"] == "F10"


def test_reads_raw_false_strings_from_store(tmp_path):
    raw = make_store(tmp_path)
    raw.setValue("click_enabled", "false")
    raw.setValue("scroll_enabled", "false")
    raw.setValue("keyboard_enabled", "true")
    raw.sync()

    s = Settings(make_store(tmp_path))
    assert s["click_enabled"] is False
    assert s["scroll_enabled"] is False
    assert s["keyboard_enabled"] is True


def test_autosave_after_set(tmp_path):
    s = Settings(make_store(tmp_path))
    s.set("click_enabled", "false")
    assert s._save_timer.isActive()

    loop = QEventLoop()
    s._save_timer.timeout.connect(loop.quit)
    QTimer.singleShot(3000, loop.quit)  # safety net
    loop.exec()

    again = Settings(make_store(tmp_path))
    assert again["click_enabled"] is False


def test_no_autosave_when_value_unchanged(settings):
    settings.set("click_enabled", "true")  # already True
    assert not settings._save_timer.isActive()


def test_reset_restores_defaults(settings):
    settings.set("click_enabled", "false")
    settings.set("move_speed", "4")
    settings.reset()
    assert settings.snapshot() == DEFAULTS


# --- profiles (export / import) -------------------------------------------

def _write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_profile_export_import_roundtrip(tmp_path):
    src = Settings(make_store(tmp_path, "src.ini"))
    src.set("click_enabled", False)
    src.set("click_fixed", 8)
    src.set("move_speed", 3.5)
    src.set("hotkey_panic", "F10")
    profile = tmp_path / "profile.json"
    src.export_profile(profile)

    data = json.loads(profile.read_text(encoding="utf-8"))
    assert set(data) == set(DEFAULTS)

    dst = Settings(make_store(tmp_path, "dst.ini"))
    applied, skipped = dst.import_profile(profile)
    assert applied == len(DEFAULTS)
    assert skipped == []
    assert dst.snapshot() == src.snapshot()
    assert type(dst["click_fixed"]) is int
    assert type(dst["move_speed"]) is float


def test_profile_import_ignores_unknown_keys(settings, tmp_path):
    profile = _write_json(tmp_path / "p.json", {
        "from_the_future": 42,
        "click_fixed": 7,
    })
    applied, skipped = settings.import_profile(profile)
    assert (applied, skipped) == (1, [])
    assert settings["click_fixed"] == 7
    assert "from_the_future" not in settings.snapshot()


def test_profile_import_reports_bad_values(settings, tmp_path):
    profile = _write_json(tmp_path / "p.json", {
        "click_enabled": "maybe",
        "move_speed": "fast",
        "hotkey_panic": None,
        "keyboard_key": ["a"],
        "click_fixed": "6",
    })
    applied, skipped = settings.import_profile(profile)
    assert applied == 1
    assert sorted(skipped) == ["click_enabled", "hotkey_panic", "keyboard_key", "move_speed"]
    assert settings["click_fixed"] == 6
    assert settings["click_enabled"] is DEFAULTS["click_enabled"]
    assert settings["move_speed"] == DEFAULTS["move_speed"]
    assert settings["hotkey_panic"] == DEFAULTS["hotkey_panic"]


def test_profile_import_emits_changed_per_key(settings, tmp_path):
    changes = []
    settings.changed.connect(lambda k, v: changes.append((k, v)))
    profile = _write_json(tmp_path / "p.json", {
        "click_enabled": "false",
        "click_fixed": 9,
        "move_speed": 2,
        "scroll_enabled": True,     # unchanged -> no signal
    })
    settings.import_profile(profile)
    assert changes == [
        ("click_enabled", False),
        ("click_fixed", 9),
        ("move_speed", 2.0),
    ]


@pytest.mark.parametrize("content", ["[1, 2]", "not json", '"text"'])
def test_profile_import_rejects_non_object(settings, tmp_path, content):
    profile = tmp_path / "p.json"
    profile.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        settings.import_profile(profile)
    assert settings.snapshot() == DEFAULTS
# --- window exclude list -----------------------------------------------------

def test_exclude_titles_default_empty(settings):
    assert DEFAULTS["switch_exclude_titles"] == ""
    assert parse_title_list(settings["switch_exclude_titles"]) == []


@pytest.mark.parametrize("raw, expected", [
    ("", []),
    (None, []),
    ("Outlook", ["Outlook"]),
    ("Outlook|Teams", ["Outlook", "Teams"]),
    ("  Outlook  | |Teams|", ["Outlook", "Teams"]),
    ("A|A|B", ["A", "B"]),
])
def test_parse_title_list(raw, expected):
    assert parse_title_list(raw) == expected


def test_format_title_list_skips_unstorable():
    assert format_title_list(["Outlook", " ", "a|b", " Teams "]) == "Outlook|Teams"


def test_exclude_titles_roundtrip(tmp_path):
    titles = ["Outlook - Inbox", "Microsoft Teams", "Notes: ünïcode"]
    s = Settings(make_store(tmp_path))
    s.set("switch_exclude_titles", format_title_list(titles))
    s.save()

    again = Settings(make_store(tmp_path))
    assert parse_title_list(again["switch_exclude_titles"]) == titles
