"""Remarks 写法的设置文件（D89、D90）：别间诊所的写法、写错时怎么办。现在诊所的写法在模板的 [examples]。"""

import re

import pytest

from app import main, note_rules, webhook_main
from app.note_rules import TEMPLATE, NoteRulesError, get_note_rules, note_rules_problem, parse_note_rules
from tests.database import PASSWORD, add_staff

TEXT = TEMPLATE.read_text(encoding="utf-8")

OTHER_CLINIC = """
[off_day]
words = ["Dr Leave", "CUTI"]
[cancel]
words = []
[[long_appointment]]
minutes = 60
words = ["60 min"]
[[long_appointment]]
minutes = 150
words = ["150 min"]
[normal_length]
words = []
[unclear_length]
words = []
words_after_a_number = ["MIN"]
[lab_work]
codes = ["FIT CROWN", "BITE-REG"]
arrived_marks = ["OK", "#in"]
not_needed_after = []
[examples]
"60 MIN" = "60 min"
"""


@pytest.fixture
def rules_file(monkeypatch, tmp_path):
    path = tmp_path / "note_rules.toml"
    monkeypatch.setenv("NOTE_RULES_FILE", str(path))
    note_rules._load.cache_clear()
    yield path
    note_rules._load.cache_clear()


def test_template_examples():
    """诊所现在的写法：模板的 [examples] 全部要对（parse 时会检查）。"""
    rules = parse_note_rules(TEXT)
    assert len(rules.examples) >= 20 and rules.describe("1 HOUR") == "60 min"


@pytest.mark.parametrize("remarks, result", [
    ("2 HOURS 30MINS", "150 min"), ("*1 HOUR* 45", "105 min"), ("1H45", "105 min"), ("1 HR & 15 MIN", "75 min"),
    ("1 HOUR + 30", "90 min"), ("1 HOUR 5 MIN", "65 min"), ("1 HOUR 90 MIN", "unclear"), ("(1H) 36", "60 min"),
    ("1 HOUR 30/10", "60 min"), ("1 HOUR 10:30", "60 min"), ("1 HOUR 0123456", "60 min"), ("1 HOUR, 36", "60 min"),
    ("1 HOUR RCT 45", "60 min"), ("1 HOUR HALF DENTURE", "60 min"), ("RCT 45 1 HOUR", "60 min"),
    ("ISSUE CROWN 36, ISSUE BRIDGE 44", "held"),
    ("C/UP AFTER ISSUE CROWN, ISSUE BRIDGE *C", "ready"), ("ISSUE BRIDGE, C/UP AFTER ISSUE CROWN *C", "held"),
    ("MMR *C + TRY IN *c 1 HOUR 45", "105 min, ready"),
])
def test_minutes_are_added_and_every_code_needs_its_mark(remarks, result):
    assert parse_note_rules(TEXT).describe(remarks) == result


def test_part_of_a_slot_takes_the_whole_slot():
    rules = parse_note_rules(TEXT)
    assert [rules.duration_slots(r) for r in ("1 HOUR 45", "2 HOUR 30", "1 HOUR 5 MIN", "S+P")] == [4, 5, 3, 1]


def test_another_clinic_uses_its_own_words(rules_file):
    rules_file.write_bytes(b"\xef\xbb\xbf" + OTHER_CLINIC.encode())       # 记事本存的 BOM
    rules = get_note_rules()
    assert rules.is_off_day("dr  leave") and rules.is_off_day("cuti") and not rules.is_off_day("OFF DAY")
    assert [rules.duration_slots(r) for r in ("S+P 60MIN", "150 MIN", "1 HOUR")] == [2, 5, 1]
    assert rules.length_is_unclear("45 min") and not rules.length_is_unclear("60 min")
    assert rules.lab_work_not_arrived("after fit crown 36") and rules.lab_work_not_arrived("FIT CROWN booked")
    assert not rules.lab_work_not_arrived("BITE REG ok") and not rules.lab_work_not_arrived("BITE-REG #IN")
    assert not rules.says_cancelled("CANCEL") and not rules.lab_work_not_arrived("ISSUE CROWN")


@pytest.mark.parametrize("old, new, message", [
    ('words = ["OFF DAY"]', 'words = ["OFF DAY]', "line"),
    ('words = ["OFF DAY"]', 'words = "OFF DAY"', "[off_day] words"),
    ('words = ["OFF DAY"]', 'words = ["OFF DAY", " "]', "empty"),
    ('words = ["OFF DAY"]', 'wrods = ["OFF DAY"]', "missing words"),
    ("[off_day]", "[offday]", "missing off_day"),
    ("arrived_marks =", "extra = 1\narrived_marks =", "unknown extra"),
    ('arrived_marks = ["*C"]', "arrived_marks = []", "at least one mark"),
    ('arrived_marks = ["*C"]', 'arrived_marks = ["(OK)"]', "end in a letter"),
    ('    "MMR",', '    "",', "empty"),
    ("minutes = 60\n", "minutes = 45\n", "minutes = 45"),
    ("minutes = 60\n", "minutes = 30\n", "minutes = 30"),
    ("minutes = 60\n", "minutes = 90\n", "twice"),
    ('"2 HOUR", "2 HR"', '"2 HOUR", "1 HR"', '"1 HR" should be 60 min, but the file makes it 120 min'),
    ('"11 HR" = "unclear"', '"11 HR" = "60 min"', '"11 HR" is unclear, expected 60 min'),
])
def test_mistakes_are_explained(old, new, message):
    assert TEXT.count(old) == 1
    with pytest.raises(NoteRulesError, match=re.escape(message)):
        parse_note_rules(TEXT.replace(old, new))


def test_a_mistake_keeps_the_last_good_file(rules_file, session, client_for):
    rules_file.write_text(OTHER_CLINIC, encoding="utf-8")
    assert get_note_rules().is_off_day("CUTI") and note_rules_problem() is None
    for bad in (TEXT.replace("minutes = 60\n", "minutes = 45\n"), None):       # 写错、文件不见了
        if bad is None:
            rules_file.unlink()
        else:
            rules_file.write_text(bad, encoding="utf-8")
        note_rules._load.cache_clear()
        assert get_note_rules().is_off_day("CUTI")
        assert "note_rules.toml" in note_rules_problem()
    add_staff(session, "amy", password=PASSWORD)
    assert "Cannot read" in client_for("amy").get("/api/note-rules").json()["problem"]
    rules_file.write_text(TEXT, encoding="utf-8")
    note_rules._load.cache_clear()
    assert get_note_rules().is_off_day("OFF DAY") and note_rules_problem() is None


@pytest.mark.parametrize("text", [None, "[off_day]"])
def test_does_not_start_without_any_good_file(rules_file, text):
    from fastapi.testclient import TestClient

    if text:
        rules_file.write_text(text)
    for app in (main.app, webhook_main.app):
        with pytest.raises(NoteRulesError, match="note_rules.toml"), TestClient(app):
            pass


def test_first_start_on_windows_copies_the_template_once(rules_file, monkeypatch, tmp_path):
    monkeypatch.delenv("NOTE_RULES_FILE")
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path))
    get_note_rules()
    path = tmp_path / "Chatbot" / "note_rules.toml"
    assert path.read_bytes() == TEMPLATE.read_bytes()
    path.write_text(OTHER_CLINIC, encoding="utf-8")
    note_rules._load.cache_clear()
    assert get_note_rules().is_off_day("CUTI") and path.read_text(encoding="utf-8") == OTHER_CLINIC


def test_check_command_prints_every_example(rules_file, capsys):
    rules_file.write_text(TEXT.replace('"11 HR" = "unclear"', '"11 HR" = "60 min"'), encoding="utf-8")
    assert note_rules.main() == 1
    out = capsys.readouterr().out
    assert '"11 HR"' in out and "expected: 60 min" in out and "[!!] 1 of" in out
    rules_file.write_text(TEXT, encoding="utf-8")
    assert note_rules.main() == 0
    assert "[OK]" in capsys.readouterr().out
