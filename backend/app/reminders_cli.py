"""在终端印出提醒名单的摘要，方便和 GPiS 对照、贴给 AI 看（Phase 5b）。

用法（在 backend/ 里）：
    python -m app.reminders_cli                 今天要提醒的日期（明天；假期前连后天）
    python -m app.reminders_cli 2026-09-02      指定预约日期（开发时拿 GPiS_Dev 的某一天当「明天」）
    python -m app.reminders_cli --note-rules 2026-07-01 2026-09-28   备注的写法在 GPiS 里读成什么（只有数目和 ID，D91）
    python -m app.reminders_cli --note-spellings 2025-09-29 2026-09-28   像规则、但没有规则认得的写法（名字不会印出来，D92）
    python -m app.reminders_cli --check-gpis    检查 GPiS 有没有名单要用的栏位（只印栏位名字）、帐号是不是只读的

预约读 GPiS（或 REMINDER_SOURCE=demo 的假资料），诊所设置读本系统的 PostgreSQL。
输出**没有病人名字、电话号码、Remarks**（D44）：号码只印代号（#1、#2 … 同一个号码同一个代号）和种类。
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from datetime import date

from fastapi import HTTPException
from sqlalchemy import select

from .api.reminders import get_reminder_source
from .availability import IGNORED_STATUSES
from .db.models import Doctor
from .db.reminders import opted_out_phones
from .db.rules import load_clinic_rules
from .db.session import new_session
from .gpis import GpisReader, NotReadOnlyError, permission_problems
from .note_rules import get_note_rules, note_rules_file
from .note_spellings import spellings_report
from .reminders import ReminderAppointment, ReminderList, build_reminder_list, clinic_today, reminder_dates


def summary(result: ReminderList, source_label: str) -> list[str]:
    """只有 ID、时间、医生、状态、原因、号码代号。测试会检查这里没有名字和号码。"""
    codes: dict[str | None, str] = {}

    def code(phone: str | None) -> str:
        if phone is None:
            return "-"
        return codes.setdefault(phone, f"#{len(codes) + 1}")

    days = ", ".join(f"{d.isoformat()} ({d:%a})" for d in result.dates)
    ready_lines = sum(len(g.lines) for g in result.ready)
    staff_lines = sum(len(g.lines) for g in result.needs_staff)
    out = [
        f"Source: {source_label}   Dates: {days}",
        f"Ready: {len(result.ready)} numbers / {ready_lines} appointments   "
        f"Needs staff: {len(result.needs_staff)} numbers / {staff_lines} appointments",
        "Not appointments: " + (", ".join(f"{r} {n}" for r, n in result.not_appointments) or "none"),
        "",
        f"{'List':<12}{'Date':<12}{'Phone':<7}{'Kind':<15}{'AppointmentIDs':<18}{'Time':<7}{'Doctor':<8}"
        f"{'Status':<11}Reasons",
    ]
    for name, groups in (("READY", result.ready), ("NEEDS_STAFF", result.needs_staff)):
        for g in groups:
            for i, ln in enumerate(g.lines):
                ids = ",".join(str(x) for x in ln.appointment_ids)
                reasons = "; ".join(g.problems) if i == 0 else ""
                out.append(
                    f"{name:<12}{g.day.isoformat():<12}{code(g.phone):<7}{g.phone_kind.value:<15}{ids:<18}"
                    f"{ln.slot.strftime('%H:%M') if ln.slot else '?':<7}{ln.doctor_id:<8}"
                    f"{(ln.status or '')[:10]:<11}{reasons}"
                )
    return out


def note_rules_summary(rows: list[ReminderAppointment]) -> list[str]:
    """每一种结果有几个、最新的 3 个 ID 和日期（在 GPiS 里查得到）。没有名字、号码、Remarks（D44）。

    Live = Status 不是 Canceled / Postpone：会占时段的。ID 只列 Live 的。
    """
    rules = get_note_rules()
    every: Counter[str] = Counter()
    live: dict[str, list[tuple[int, date]]] = defaultdict(list)
    unclear: Counter[str] = Counter()
    for a in rows:
        remarks = a.remarks or ""
        results = rules.describe(remarks).split(", ")
        if rules.only_some_arrived(remarks):
            results.append("held: only some codes marked")
        every.update(results)
        if (a.status or "").strip().lower() in IGNORED_STATUSES:
            continue
        for result in results:
            live[result].append((a.appointment_id, a.appointment_date))
        if "unclear" in results:
            unclear[rules.unclear_text(remarks)] += 1
    n_live = sum((a.status or "").strip().lower() not in IGNORED_STATUSES for a in rows)
    lines = [
        f"File: {note_rules_file()}",
        f"Appointments: {len(rows)}   Live (Status not Canceled / Postpone): {n_live}",
        "",
        f"{'Result':<30}{'All':>7}{'Live':>7}   Newest live AppointmentIDs",
    ]
    always = ["held", "held: only some codes marked", "ready", "not held", "unclear", "cancelled", "off day"]
    for result in always + sorted(every.keys() - set(always), key=lambda r: int(r.split()[0])):
        found = sorted(live[result])
        lines.append(f"{result:<30}{every[result]:>7}{len(found):>7}   {', '.join(f'{i} ({day})' for i, day in found[-3:])}")
    lines += ["", "Unclear lengths (live): " + (", ".join(f"{text} x{n}" for text, n in unclear.most_common(20)) or "none")]
    return lines


def check_gpis() -> int:
    source = get_reminder_source()
    if not isinstance(source, GpisReader):
        print("REMINDER_SOURCE=demo：不连 GPiS，没有东西要检查。")
        return 0
    try:
        missing = source.missing_columns()
        perms = source.permissions()
    except NotReadOnlyError as e:
        print(f"[!!] {e}")
        print("     GPIS_CONNECTION_STRING 要用只读帐号（UID=chatbot_reader），见 sql/README.md「只读帐号」。")
        return 1
    if missing:
        print("[!!] GPiS 少了这些栏位（把这几行贴回来，程序要改）：")
        for m in missing:
            print(f"     {m}")
        return 1
    print(f"[OK] {source.label} 有提醒名单要用的全部栏位。")

    problems, warnings = permission_problems(perms)
    if problems:
        print(f"[!!] 帐号 {perms.LoginName} 不是只读的：")
        for p in problems:
            print(f"     {p}")
        print("     读主机的 GPiS 时系统会拒绝。开发电脑用 Windows 帐号（Trusted_Connection）连 GPiS_Dev 时，看到这个是正常的。")
    else:
        print(f"[OK] 帐号 {perms.LoginName} 是只读的：读得到预约，读不到 Tbl_User，不能写、不能备份。")
    for w in warnings:
        print(f"[提醒] {w}")
    return 1 if problems and source.is_production else 0


def main(argv: list[str]) -> int:
    try:
        return _run(argv)
    except HTTPException as e:      # 例：没有设置 GPIS_CONNECTION_STRING
        print(e.detail)
        return 1


def _run(argv: list[str]) -> int:
    if argv == ["--check-gpis"]:
        return check_gpis()
    show = argv[:1] == ["--note-spellings"] and "--show-words" in argv
    if show:
        argv = [a for a in argv if a != "--show-words"]
    if len(argv) == 3 and argv[0] in ("--note-rules", "--note-spellings"):
        first, last = date.fromisoformat(argv[1]), date.fromisoformat(argv[2])
        source = get_reminder_source()
        print(f"Source: {source.label}   Dates: {first} to {last}")
        rows = source.reminder_appointments(first, last)
        print("\n".join(note_rules_summary(rows) if argv[0] == "--note-rules" else spellings_report(get_note_rules(), rows, show)))
        return 0
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print(__doc__)
        return 2
    with new_session() as session:
        rules = load_clinic_rules(session)
        doctor_names = {d.id: d.display_name for d in session.scalars(select(Doctor))}
        opted_out = opted_out_phones(session)
    dates = [date.fromisoformat(argv[0])] if argv else reminder_dates(clinic_today(), rules.closures)
    source = get_reminder_source()
    rows = source.reminder_appointments(min(dates), max(dates))
    print("\n".join(summary(build_reminder_list(dates, rows, rules, doctor_names, opted_out=opted_out), source.label)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
