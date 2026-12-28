"""Remarks 写法的设置文件（D89）：别间诊所的写法、写错时要停下来。现在诊所的写法在 test_availability、test_reminders 测。"""

import re

import pytest

from app.note_rules import DEFAULT_FILE, NoteRulesError, get_note_rules, parse_note_rules

TEXT = DEFAULT_FILE.read_text(encoding="utf-8")

OTHER_CLINIC = """
[off_day]
words = ["Dr Leave", "CUTI"]

[[long_appointment]]
minutes = 60
words = ["60 min"]

[[long_appointment]]
minutes = 150
words = ["160 min"]

[unclear_length]
words = []
words_after_a_number = ["MIN"]

[lab_work]
codes = ["FIT CROWN", "BITE-REG"]
arrived_mark = "(OK)"
not_needed_after = []
"""


@pytest.fixture
def use_file(monkeypatch, tmp_path):
    def use(data: bytes | None):
        path = tmp_path / "note-rules.toml"
        if data is not None:
            path.write_bytes(data)
        monkeypatch.setenv("NOTE_RULES_FILE", str(path))
        get_note_rules.cache_clear()

    yield use
    get_note_rules.cache_clear()


def test_another_clinic_uses_its_own_words(use_file):
    use_file(b"\xef\xbb\xbf" + OTHER_CLINIC.encode())       # 记事本存的 BOM
    rules = get_note_rules()
    assert rules.is_off_day("dr  leave") and rules.is_off_day("cuti") and not rules.is_off_day("OFF DAY")
    # 对上几个时用最长的，和文件里的先后没有关系
    assert [rules.duration_slots(r) for r in ("S+P 60MIN", "160 MIN", "1 HOUR")] == [2, 5, 1]
    assert rules.length_is_unclear("45 min") and not rules.length_is_unclear("60 min")
    assert rules.lab_work_not_arrived("after fit crown 36")
    assert rules.lab_work_not_arrived("bite reg") and not rules.lab_work_not_arrived("BITE-REG (OK)")
    assert rules.lab_work_not_arrived("FIT CROWN (ok)")
    assert not rules.lab_work_not_arrived("ISSUE CROWN")


def test_a_clinic_without_lab_codes():
    rules = parse_note_rules(re.sub(r"codes = \[.*?\n\]", "codes = []", TEXT, flags=re.S))
    assert not rules.lab_work_not_arrived("ISSUE CROWN 36")


@pytest.mark.parametrize("old, new, message", [
    ('words = ["OFF DAY"]', 'words = ["OFF DAY]', "line"),
    ('words = ["OFF DAY"]', 'words = "OFF DAY"', "[off_day] words"),
    ('words = ["OFF DAY"]', 'words = ["OFF DAY", " "]', "empty"),
    ('words = ["OFF DAY"]', 'wrods = ["OFF DAY"]', "missing words"),
    ("[off_day]", "[offday]", "missing off_day"),
    ("arrived_mark =", "extra = 1\narrived_mark =", "unknown extra"),
    ('arrived_mark = "*C"', 'arrived_mark = ""', "arrived_mark"),
    ("minutes = 60", "minutes = 45", "minutes = 45"),
    ("minutes = 60", "minutes = 90", "twice"),
])
def test_mistakes_are_explained(old, new, message):
    assert TEXT.count(old) == 1
    with pytest.raises(NoteRulesError) as e:
        parse_note_rules(TEXT.replace(old, new))
    assert message in str(e.value)


@pytest.mark.parametrize("data", [None, b"[off_day]"])
def test_the_system_does_not_start_with_a_bad_file(use_file, data):
    from fastapi.testclient import TestClient

    from app import main, webhook_main

    use_file(data)
    for app in (main.app, webhook_main.app):
        with pytest.raises(NoteRulesError, match="note-rules.toml"), TestClient(app):
            pass
