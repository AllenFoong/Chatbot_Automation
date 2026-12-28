"""诊所员工在 GPiS 的 Remarks 里怎么写（D89、D90）：OFF DAY、1 HOUR、ISSUE D、*C …

写法放在设置文件，不写在程序里：每间诊所不一样。用哪个文件（note_rules_file）：
.env 的 NOTE_RULES_FILE → Windows 的 %PROGRAMDATA%\\Chatbot\\note_rules.toml（没有就从模板复制一份）→ 模板本身。

文件有错：用上一次没有错的那一份（同一个文件夹的 note_rules.last-good.toml），Admin Platform 显示红色提示；
没有上一份就不启动。猜错的话会推荐已经有人的时间，或太早提醒病人。

检查文件、印出「备注 → 结果」：python -m app.note_rules
"""

from __future__ import annotations

import logging
import os
import re
import sys
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)

SLOT_MINUTES = 30
TEMPLATE = Path(__file__).resolve().parent.parent / "clinic" / "note_rules.toml"

_GAP = r"[\s*]*"            # 写法的字中间可以有空格、*
# 前面是数字或「1 AND A」的 HALF HOUR 不是 30 分钟（1 AND A HALF HOUR = 90）
_MORE_THAN_HALF = re.compile(r"(?:[0-9&+]|(?<![A-Z])(?:AND|N|A))[\s*]*$", re.I)


class NoteRulesError(RuntimeError):
    """设置文件找不到或写错。"""


def normalize_remarks(remarks: str | None) -> str:
    """转大写、去掉空格、Tab 和 *（和 SQL 的 R 一样）。"""
    return (remarks or "").replace(" ", "").replace("\t", "").replace("*", "").upper()


def _phrase(word: str) -> str:
    """数字前面不能还有数字（1 HR 不是 11 HR、11.1 HR）；最后只有一个字母的，后面不能接字母（1H 不是 1 HYGIENE）。

    比对的是原文，不是去掉空格之后的：不然 RCT 36 1 HOUR 会变成 361HOUR。
    """
    chars = normalize_remarks(word)
    before = r"(?<![0-9])(?<![0-9][./])" if chars[0].isdigit() else ""
    after = "(?![A-Z])" if re.search(r"(?:^|[^A-Z])[A-Z]$", chars) else ""
    return before + _GAP.join(re.escape(c) for c in chars) + after


def _code(code: str) -> str:
    """"TRY-IN" → TRY\\s*-?\\s*IN；"ISSUE D" → ISSUE\\s*D"""
    parts = [r"\s*".join(re.escape(p) for p in part.split()) for part in code.split("-")]
    return r"\s*-?\s*".join(parts)


def _any(patterns: list[str], template: str = "(?:{})") -> re.Pattern[str]:
    # 没有写法 = 永远对不上
    return re.compile(template.format("|".join(patterns)) if patterns else r"(?!)", re.I)


def _codes(words: tuple[str, ...]) -> re.Pattern[str]:
    # 前后不能接字母：TISSUE 不是 ISSUE
    return _any([_code(w) for w in sorted(words, key=len, reverse=True)], r"(?<![A-Z])(?:{})(?![A-Z])")


def _mark(mark: str) -> str:
    # 后面不能接字母（*CROWN），也不能接 /（*C/UP 是疗程）
    return (r"(?<![A-Z])" if mark[0].isalpha() else "") + re.escape(mark) + r"(?![A-Z/])"


@dataclass(frozen=True)
class NoteRules:
    off_day: tuple[str, ...]
    cancel: tuple[str, ...]
    long_appointments: tuple[tuple[int, tuple[str, ...]], ...]     # (占几格, 写法)，长的在前面
    normal_length: tuple[str, ...]
    unclear_words: tuple[str, ...]
    unclear_after_number: tuple[str, ...]
    lab_codes: tuple[str, ...]
    arrived_marks: tuple[str, ...]
    not_needed_after: tuple[str, ...]
    examples: tuple[tuple[str, str], ...]

    def __post_init__(self) -> None:
        def keep(name: str, value: object) -> None:
            object.__setattr__(self, name, value)

        keep("_off_day", _any([_phrase(w) for w in self.off_day]))
        keep("_cancel", _codes(self.cancel))
        keep("_long", [(slots, _any([_phrase(w) for w in words])) for slots, words in self.long_appointments])
        keep("_normal", _any([_phrase(w) for w in self.normal_length]))
        keep("_unclear", _any([_phrase(w) for w in self.unclear_words]
                              + [f"[0-9]{_GAP}{_phrase(w)}" for w in self.unclear_after_number]))
        keep("_lab", _codes(self.lab_codes))
        keep("_not_needed", _any([_code(w) for w in self.not_needed_after], r"(?:{})\s*$"))
        keep("_arrived", _any([_mark(m) for m in self.arrived_marks]))

    def is_off_day(self, remarks: str | None) -> bool:
        return self._off_day.search(remarks or "") is not None

    def says_cancelled(self, remarks: str | None) -> bool:
        return self._cancel.search(remarks or "") is not None

    def _length(self, remarks: str | None) -> int | None:
        """占几格；None = 有写时长但看不懂。先后：长的 → 平常的 → 看不懂的。"""
        r = remarks or ""
        for slots, pattern in self._long:
            if pattern.search(r):
                return slots
        rest = self._normal.sub(lambda m: m[0] if _MORE_THAN_HALF.search(r[:m.start()]) else " ", r)
        return None if self._unclear.search(rest) else 1

    def duration_slots(self, remarks: str | None) -> int:
        return self._length(remarks) or 1

    def length_is_unclear(self, remarks: str | None) -> bool:
        """→ 当天转人工。"""
        return self._length(remarks) is None

    def _lab_status(self, remarks: str | None) -> str | None:
        r = remarks or ""
        found = list(self._lab.finditer(r))
        if not found:
            return None
        # 紧接在 AFTER 后面的代码不算（D57）；AFTER 在代码后面照常要等
        needed = next((m for m in found if not self._not_needed.search(r[:m.start()])), None)
        if needed is None:
            return "not held"
        return "ready" if self._arrived.search(r, needed.end()) else "held"

    def lab_work_not_arrived(self, remarks: str | None) -> bool:
        """有要等技工所的代码，但后面没有「到了」的记号（D50、D51）。"""
        return self._lab_status(remarks) == "held"

    def describe(self, remarks: str) -> str:
        """这条备注的结果，[examples] 用的写法。"""
        slots = self._length(remarks)
        results = [
            "off day" if self.is_off_day(remarks) else None,
            "cancelled" if self.says_cancelled(remarks) else None,
            "unclear" if slots is None else f"{slots * SLOT_MINUTES} min" if slots > 1 else None,
            self._lab_status(remarks),
        ]
        return ", ".join(r for r in results if r) or f"{SLOT_MINUTES} min"

    def wrong_examples(self) -> list[str]:
        return [f'"{remark}" is {got}, expected {expected}' for remark, expected in self.examples
                if (got := self.describe(remark)) != expected]


# ---------- 读文件 ----------

def _table(value: object, where: str, keys: set[str]) -> dict:
    if not isinstance(value, dict):
        raise NoteRulesError(f"{where} is not a section")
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
    if any(not re.search(r"[^\W_]", w) for w in words):
        raise NoteRulesError(f"{where} {key}: one of the words is empty")
    return tuple(w.strip() for w in words)


def _check_words(rules: NoteRules) -> None:
    """每一个写法自己要得到那一段说的结果：抓出放错段、被别段抢走的。"""
    expected = [("[off_day]", w, "off day") for w in rules.off_day]
    expected += [("[cancel]", w, "cancelled") for w in rules.cancel]
    expected += [("[[long_appointment]]", w, f"{slots * SLOT_MINUTES} min")
                 for slots, words in rules.long_appointments for w in words]
    expected += [("[normal_length]", w, f"{SLOT_MINUTES} min") for w in rules.normal_length]
    for code in rules.lab_codes:
        expected.append(("[lab_work]", code, "held"))
        expected += [("[lab_work]", f"{code} {mark}", "ready") for mark in rules.arrived_marks]
        expected += [("[lab_work]", f"{word} {code}", "not held") for word in rules.not_needed_after]
    for where, remark, result in expected:
        if (got := rules.describe(remark)) != result:
            raise NoteRulesError(f'{where}: "{remark}" should be {result}, but the file makes it {got}')


def parse_note_rules(text: str, check_examples: bool = True) -> NoteRules:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise NoteRulesError(str(e)) from None
    _table(data, "The file", {
        "off_day", "cancel", "long_appointment", "normal_length", "unclear_length", "lab_work", "examples"})

    off_day = _table(data["off_day"], "[off_day]", {"words"})
    cancel = _table(data["cancel"], "[cancel]", {"words"})
    normal = _table(data["normal_length"], "[normal_length]", {"words"})
    unclear = _table(data["unclear_length"], "[unclear_length]", {"words", "words_after_a_number"})
    lab = _table(data["lab_work"], "[lab_work]", {"codes", "arrived_marks", "not_needed_after"})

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
        long_appointments[slots] = _words(table, "words", f"[[long_appointment]] {minutes}")

    codes = _words(lab, "codes", "[lab_work]")
    marks = _words(lab, "arrived_marks", "[lab_work]")
    if codes and not marks:
        raise NoteRulesError('[lab_work] arrived_marks: write at least one mark, for example ["*C"]')
    if bad := [m for m in marks if not m[-1].isalpha()]:
        raise NoteRulesError(f'[lab_work] arrived_marks: "{bad[0]}" must end in a letter')

    examples = data["examples"]
    if not isinstance(examples, dict) or not examples or not all(isinstance(v, str) for v in examples.values()):
        raise NoteRulesError('[examples]: write at least one line, for example "1 HOUR" = "60 min"')

    rules = NoteRules(
        off_day=_words(off_day, "words", "[off_day]"),
        cancel=_words(cancel, "words", "[cancel]"),
        long_appointments=tuple(sorted(long_appointments.items(), reverse=True)),
        normal_length=_words(normal, "words", "[normal_length]"),
        unclear_words=_words(unclear, "words", "[unclear_length]"),
        unclear_after_number=_words(unclear, "words_after_a_number", "[unclear_length]"),
        lab_codes=codes,
        arrived_marks=marks,
        not_needed_after=_words(lab, "not_needed_after", "[lab_work]"),
        examples=tuple(examples.items()),
    )
    _check_words(rules)
    if check_examples and (wrong := rules.wrong_examples()):
        raise NoteRulesError("[examples]: " + "; ".join(wrong))
    return rules


def note_rules_file() -> Path:
    if path := os.environ.get("NOTE_RULES_FILE", "").strip():
        return Path(path)
    if not (program_data := os.environ.get("PROGRAMDATA", "").strip()):
        return TEMPLATE                     # 不是 Windows（线上测试版、云端）
    path = Path(program_data) / "Chatbot" / "note_rules.toml"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:          # x：已经有就不动，绝不盖掉诊所改过的
            f.write(TEMPLATE.read_bytes())
        log.warning("Copied the note rules template to %s. EDIT BEFORE USE at a new clinic.", path)
    except FileExistsError:
        pass
    except OSError as e:
        raise NoteRulesError(f"Cannot create the note rules file {path}: {e}") from None
    return path


def _last_good(path: Path) -> Path:
    return path.with_name(f"{path.stem}.last-good.toml")


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")     # -sig：记事本可能在最前面加 BOM
    except (OSError, UnicodeDecodeError) as e:
        raise NoteRulesError(f"Cannot read the note rules file {path}: {e}") from None


def _parse(path: Path, text: str) -> NoteRules:
    try:
        return parse_note_rules(text)
    except NoteRulesError as e:
        raise NoteRulesError(f"Note rules file {path}: {e}") from None


def _keep_last_good(path: Path, text: str) -> None:
    good = _last_good(path)
    try:
        if good.exists() and good.read_text(encoding="utf-8") == text:
            return
        new = good.with_name(f"{good.name}.{os.getpid()}")
        new.write_text(text, encoding="utf-8")
        new.replace(good)
    except (OSError, UnicodeDecodeError) as e:
        log.warning("Cannot save %s: %s", good, e)      # 只是没有后备，照样启动


@lru_cache
def _load() -> tuple[NoteRules, str | None]:
    """只读一次；改了文件要重开系统。回传 (规则, 文件的问题)：有问题 = 现在用的是上一份。"""
    path = note_rules_file()
    try:
        text = _read(path)
        rules = _parse(path, text)
    except NoteRulesError as problem:
        try:
            good = _last_good(path)
            rules = _parse(good, _read(good))
        except NoteRulesError:
            raise problem from None                     # 没有上一份可以用：不启动
        log.error("%s. Using the last good copy: %s", problem, good)
        return rules, str(problem)
    if path != TEMPLATE:
        _keep_last_good(path, text)
    return rules, None


def get_note_rules() -> NoteRules:
    return _load()[0]


def note_rules_problem() -> str | None:
    return _load()[1]


def main() -> int:
    import app.config  # noqa: F401  载入 backend/.env

    try:
        path = note_rules_file()
        print(f"File: {path}\n")
        rules = parse_note_rules(_read(path), check_examples=False)
    except NoteRulesError as e:
        print(f"[!!] {e}")
        return 1
    width = max(len(remark) for remark, _ in rules.examples) + 2
    for remark, expected in rules.examples:
        got = rules.describe(remark)
        quoted = f'"{remark}"'
        print(f"{quoted:<{width}} -> {got}" + ("" if got == expected else f"     [!!] expected: {expected}"))
    wrong = len(rules.wrong_examples())
    print(f"\n[!!] {wrong} of {len(rules.examples)} are different. Fix the words or the examples."
          if wrong else f"\n[OK] All {len(rules.examples)} examples are as expected. Restart the system to use the file.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
