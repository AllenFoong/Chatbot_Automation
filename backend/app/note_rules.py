"""诊所员工在 GPiS 的 Remarks 里怎么写（D89）：OFF DAY、1 HOUR、ISSUE D、*C …

写法放在设置文件，不写在程序里：每间诊所不一样。默认是 backend/clinic/note-rules.toml；
别间诊所在 .env 用 NOTE_RULES_FILE 指到自己的文件。文件有错就不启动，写明哪里要改：
猜错的话会推荐已经有人的时间，或太早提醒病人。

检查文件：python -m app.note_rules
"""

from __future__ import annotations

import os
import re
import sys
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SLOT_MINUTES = 30
DEFAULT_FILE = Path(__file__).resolve().parent.parent / "clinic" / "note-rules.toml"


class NoteRulesError(RuntimeError):
    """设置文件找不到或写错。"""


def normalize_remarks(remarks: str | None) -> str:
    """Remarks 转大写、去掉空格、Tab 和 *（和 SQL 的 R 一样）。"""
    return (remarks or "").replace(" ", "").replace("\t", "").replace("*", "").upper()


@dataclass(frozen=True)
class NoteRules:
    off_day: tuple[str, ...]
    long_appointments: tuple[tuple[int, tuple[str, ...]], ...]     # (占几格, 写法)，长的在前面
    unclear_words: tuple[str, ...]
    unclear_after_number: tuple[str, ...]
    lab_codes: tuple[str, ...]
    arrived_mark: str
    not_needed_after: tuple[str, ...]

    def __post_init__(self) -> None:
        # 代码前后不能接字母（TISSUE 不是 ISSUE）；空格可有可无，- 也可以写成空格
        codes = "|".join(_loose(c) for c in sorted(self.lab_codes, key=len, reverse=True))
        before = "|".join(_loose(w) for w in self.not_needed_after)
        object.__setattr__(self, "_lab", re.compile(rf"(?<![A-Z])(?:{codes})(?![A-Z])", re.I) if codes else None)
        object.__setattr__(self, "_before", re.compile(rf"(?:{before})\s*$", re.I) if before else None)
        # 照原样比对，大小写也要一样（D51）；后面不能再接字母
        object.__setattr__(self, "_arrived", re.compile(re.escape(self.arrived_mark) + r"(?![A-Za-z])"))

    def is_off_day(self, remarks: str | None) -> bool:
        r = normalize_remarks(remarks)
        return any(w in r for w in self.off_day)

    def duration_slots(self, remarks: str | None) -> int:
        r = normalize_remarks(remarks)
        return next((slots for slots, words in self.long_appointments if any(w in r for w in words)), 1)

    def length_is_unclear(self, remarks: str | None) -> bool:
        """有写时长，但看不懂 → 当天转人工。"""
        r = normalize_remarks(remarks)
        return self.duration_slots(remarks) == 1 and (
            any(w in r for w in self.unclear_words)
            or any(re.search("[0-9]" + re.escape(w), r) for w in self.unclear_after_number)
        )

    def lab_work_not_arrived(self, remarks: str | None) -> bool:
        """有要等技工所的代码，但后面没有「到了」的记号（D50、D51）。AFTER 后面的代码不算（D57）。"""
        if self._lab is None:
            return False
        r = remarks or ""
        m = next((m for m in self._lab.finditer(r)
                  if self._before is None or not self._before.search(r, 0, m.start())), None)
        return m is not None and self._arrived.search(r, m.end()) is None


def _loose(code: str) -> str:
    """"TRY-IN" → TRY\\s*-?\\s*IN；"ISSUE D" → ISSUE\\s*D"""
    words = [r"\s*".join(re.escape(p) for p in part.split()) for part in code.split("-")]
    return r"\s*-?\s*".join(words)


def _table(value: object, where: str, keys: set[str]) -> dict:
    if not isinstance(value, dict):
        raise NoteRulesError(f"{where} is missing")
    if missing := keys - value.keys():
        raise NoteRulesError(f"{where}: missing {', '.join(sorted(missing))}")
    if unknown := value.keys() - keys:
        raise NoteRulesError(f"{where}: unknown {', '.join(sorted(unknown))}")
    return value


def _words(table: dict, key: str, where: str) -> tuple[str, ...]:
    words = table[key]
    if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
        raise NoteRulesError(f'{where} {key}: write a list of words, for example ["OFF DAY"]')
    # 空白的写法会对上每一条 Remarks
    if any(not normalize_remarks(w).strip("-") for w in words):
        raise NoteRulesError(f"{where} {key}: one of the words is empty")
    return tuple(words)


def parse_note_rules(text: str) -> NoteRules:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise NoteRulesError(str(e)) from None
    _table(data, "The file", {"off_day", "long_appointment", "unclear_length", "lab_work"})

    off_day = _table(data["off_day"], "[off_day]", {"words"})
    unclear = _table(data["unclear_length"], "[unclear_length]", {"words", "words_after_a_number"})
    lab = _table(data["lab_work"], "[lab_work]", {"codes", "arrived_mark", "not_needed_after"})

    lengths = data["long_appointment"]
    if not isinstance(lengths, list):
        raise NoteRulesError("long_appointment: write [[long_appointment]] with two brackets")
    long_appointments: dict[int, tuple[str, ...]] = {}
    for item in lengths:
        table = _table(item, "[[long_appointment]]", {"minutes", "words"})
        minutes = table["minutes"]
        if type(minutes) is not int or minutes <= SLOT_MINUTES or minutes % SLOT_MINUTES:
            raise NoteRulesError(f"[[long_appointment]] minutes = {minutes!r}: use 60, 90, 120 ...")
        slots = minutes // SLOT_MINUTES
        if slots in long_appointments:
            raise NoteRulesError(f"[[long_appointment]] minutes = {minutes} is there twice")
        words = _words(table, "words", f"[[long_appointment]] {minutes}")
        long_appointments[slots] = tuple(normalize_remarks(w) for w in words)

    mark = lab["arrived_mark"]
    if not isinstance(mark, str) or not mark.strip():
        raise NoteRulesError('[lab_work] arrived_mark: write the mark, for example "*C"')

    def normalized(table: dict, key: str, where: str) -> tuple[str, ...]:
        return tuple(normalize_remarks(w) for w in _words(table, key, where))

    return NoteRules(
        off_day=normalized(off_day, "words", "[off_day]"),
        long_appointments=tuple(sorted(long_appointments.items(), reverse=True)),
        unclear_words=normalized(unclear, "words", "[unclear_length]"),
        unclear_after_number=normalized(unclear, "words_after_a_number", "[unclear_length]"),
        lab_codes=_words(lab, "codes", "[lab_work]"),
        arrived_mark=mark.strip(),
        not_needed_after=_words(lab, "not_needed_after", "[lab_work]"),
    )


def note_rules_file() -> Path:
    path = os.environ.get("NOTE_RULES_FILE", "").strip()
    return Path(path) if path else DEFAULT_FILE


@lru_cache
def get_note_rules() -> NoteRules:
    """只读一次；改了文件要重开系统。"""
    path = note_rules_file()
    try:
        # utf-8-sig：Windows 的记事本可能在最前面加 BOM
        return parse_note_rules(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as e:
        raise NoteRulesError(f"Cannot read the note rules file {path}: {e}") from None
    except NoteRulesError as e:
        raise NoteRulesError(f"Note rules file {path}: {e}") from None


def main() -> int:
    import app.config  # noqa: F401  载入 backend/.env

    try:
        rules = get_note_rules()
    except NoteRulesError as e:
        print(f"[!!] {e}")
        return 1
    print(f"[OK] {note_rules_file()}")
    print(f"Off day: {', '.join(rules.off_day) or '-'}")
    for slots, words in reversed(rules.long_appointments):
        print(f"{slots * SLOT_MINUTES} minutes: {', '.join(words)}")
    print(f"Lab work: {', '.join(rules.lab_codes) or '-'}   Arrived: {rules.arrived_mark}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
