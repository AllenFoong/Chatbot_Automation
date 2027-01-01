"""找出备注里像时长、戴牙、到了、取消、休息，但 note_rules.toml 没有认出来的写法（D92）。

没有一条规则认得的备注，结果是 30 min，和真的 30 分钟分不出来。这里把可疑的列出来给人看。

Remarks 也可能有病人的名字（docs/gpis-database.md B5）：只印下面固定的字、数字，其他的字只留第一个字母，
例 1 H***（D44）。--show-words 印出完整的字：只给自己在诊所的电脑上看，结果不可以贴给 AI。
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator

from .availability import IGNORED_STATUSES
from .note_rules import NoteRules
from .reminders import ReminderAppointment

_WORD = r"(?![A-Z])"
_TIME = re.compile(rf"(?<![0-9])([0-9]{{1,3}}(?:[.,/][0-9]{{1,2}})?)\s*(H[A-Z]{{0,6}}|MIN[A-Z]{{0,4}}|JAM|SLOTS?|小时|分钟){_WORD}")
_TIME_WORDS = {"H", "HR", "HRS", "HOUR", "HOURS", "MIN", "MINS", "MINUTE", "MINUTES", "MINIT", "JAM", "HARI", "SLOT", "SLOTS", "小时", "分钟"}
_TIME_ALONE = re.compile(r"(?<![A-Z])(LONG|DOUBLE|TWO SLOTS?)(?![A-Z])|(小时)")
_LAB = re.compile(rf"(?<![A-Z])(ISSUED?|ISUE|ISSU|FIT|INSERT|CEMENT|DELIVER|DELIVERY|ONLAY|INLAY|TRYING)\s*([A-Z]*){_WORD}")
_LAB_WORDS = {"CR", "CRN", "CROWNS", "BR", "BRIDGES", "DEN", "DENT", "DENTURES", "IMP", "IMPLANTS", "RETAINER", "RETAINERS",
              "ALIGNER", "ALIGNERS", "GUARD", "NIGHTGUARD", "NG", "SPLINT", "ONLAY", "INLAY", "PFM", "F", "P", "G", "R",
              "I", "M", "V", "AA", "EXPANDER", "MOUTHGUARD", "PROTEMP", "PROTEMPT", "REPAIR", "ROWN", "TWINBLOCK", "VENNER",
              "INVISALIGN", "ESSIX"}
_MARK_WORDS = {"LAB", "LATE", "WAIT", "WAITING", "WITH", "NEED", "NOT", "NO", "NEW", "DONE", "DR", "ORDER", "OK"}
_ARRIVED = re.compile(r"\*\s*C(?![A-Z])")
_MARK = re.compile(r"\*\s*([A-Z]*)|(?<![A-Z(])C\s*\*")
_CANCEL = re.compile(rf"(?<![A-Z])(CANC[A-Z]*|CXL|CNCL|POSTPONED?|RESCH[A-Z]*|NO\s*-\s*SHOW|DNA|FTA|NOT COMING){_WORD}")
_CANCEL_WORDS = {"CANCEL", "CANCELED", "CANCELLED", "CANCL", "CANCLE", "CANCLED", "RESCHEDULE", "RESCHEDULED"}
_OFF = re.compile(rf"(?<![A-Z])(OFF|LEAVE|ON LEAVE|HALF DAY|MC|CUTI|HOLIDAY|CLOSED?|MEETING){_WORD}")


def _mask(word: str, known: set[str], show: bool) -> str:
    return word if show or not word or word in known else word[0] + "***"


def unknown_spellings(rules: NoteRules, remarks: str | None, show: bool = False) -> Iterator[tuple[str, str]]:
    """(哪一种, 印出来的写法)。已经被规则认出来的不列。"""
    r = (remarks or "").upper()
    if rules.duration_slots(r) == 1 and not rules.length_is_unclear(r):
        for m in _TIME.finditer(r):
            if "/" in m[1] and rules.duration_slots(f"{m[1]} {m[2]}") == 1:
                continue  # 1/2 HOUR 是认得的半小时
            if m[2].startswith("MIN") and float(re.sub("[,/]", ".", m[1])) <= 30:
                continue  # 20MIN、30MIN 本来就是一格（W24）
            yield "length", f"{m[1]} {_mask(m[2], _TIME_WORDS, show)}"
        for m in _TIME_ALONE.finditer(r):
            yield "length", m[0]
    status = rules.lab_status(r)
    if status is None:
        for m in _LAB.finditer(r):
            yield "lab", f"{m[1]} {_mask(m[2], _LAB_WORDS, show)}".strip()
    if status == "held":
        for m in _MARK.finditer(r):
            mark = m[0] if m[1] is None or len(m[1]) <= 1 else "*" + _mask(m[1], _MARK_WORDS, show)
            yield "mark", " ".join(mark.split())
    if not rules.says_cancelled(r):
        for m in _CANCEL.finditer(r):
            yield "cancel", m[1] if show or not m[1].startswith(("CANC", "RESC")) or m[1] in _CANCEL_WORDS else m[1][:4] + "***"
    if not rules.is_off_day(r):
        for m in _OFF.finditer(r):
            yield "off day", m[1]


def spellings_report(rules: NoteRules, rows: list[ReminderAppointment], show: bool = False) -> list[str]:
    found: dict[tuple[str, str], dict[int, str]] = defaultdict(dict)
    arrived: set[int] = set()
    for a in rows:
        if (a.status or "").strip().lower() in IGNORED_STATUSES:
            continue
        if _ARRIVED.search((a.remarks or "").upper()):
            arrived.add(a.appointment_id)
        for key in unknown_spellings(rules, a.remarks, show):
            found[key][a.appointment_id] = f"{a.appointment_id} ({a.appointment_date})"
    lines = ["FULL WORDS: for your own screen only. A word can be a patient's name, so do not paste this.", ""] if show else []
    lines += ["Written in Remarks, but no rule uses it. Look up the ID in GPiS when it may matter:", ""]
    if not found:
        return lines + ["none"]
    lines.append(f"{'Kind':<9}{'Spelling':<22}{'Count':>6}{'With *C':>9}   Newest AppointmentIDs")
    for (kind, text), ids in sorted(found.items(), key=lambda x: (x[0][0], -len(x[1]), x[0][1])):
        newest = [ids[i] for i in sorted(ids)[-3:]]
        lines.append(f"{kind:<9}{text:<22}{len(ids):>6}{len(arrived & ids.keys()):>9}   {', '.join(newest)}")
    return lines
