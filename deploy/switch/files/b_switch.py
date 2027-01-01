"""电脑 B：读旧系统自己的资料，抄到电脑 A（D95）。由 b-read.ps1、b-connect.ps1 执行，用 B 的 venv。

    python b_switch.py <B 的 backend 文件夹> read
    python b_switch.py <B 的 backend 文件夹> copy <A 的 IP> <A 的 cert.pem>

- B 的数据库、GPiS 都只读。A 那边只经过 A 自己的 Admin API（要 A 的 admin 密码），和员工在网页上打进去一样。
- 病人的号码只在 B 到 A 的 https 里传：不写档案、不印出来，画面上只有数目。
- 可以重跑：A 已经有的不动。
"""

from __future__ import annotations

import getpass
import json
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from http.cookiejar import CookieJar
from pathlib import Path


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(f"{status} {detail}")
        self.status = status


class A:
    """电脑 A 的 Admin API。只信任 cafile 那一张证书；不经过 proxy。"""

    def __init__(self, base: str, cafile: str | None = None):
        handlers = [urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(CookieJar())]
        if cafile:
            handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=cafile)))
        self.base, self.opener = base, urllib.request.build_opener(*handlers)

    def call(self, method: str, path: str, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data, {"Content-Type": "application/json"}, method=method)
        try:
            with self.opener.open(req, timeout=60) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read()).get("detail", "")
            except ValueError:
                detail = ""
            raise ApiError(e.code, str(detail)) from None
        return json.loads(raw) if raw else None


def read_b() -> dict:
    """B 自己数据库里要带过去的设定。"""
    from sqlalchemy import select

    from app.db.models import (
        ClinicClosure, ClinicSettings, Doctor, DoctorLeave, Reminder, ReminderStatus, Service, Staff,
    )
    from app.db.reminders import opted_out_phones
    from app.db.session import new_session

    def hhmm(t):
        return t.isoformat() if t else None

    today = date.today()
    with new_session() as s:
        settings = s.get(ClinicSettings, 1)
        return {
            "no_wa": sorted(opted_out_phones(s)),
            "closures": {c.closure_date.isoformat(): c.reason for c in s.scalars(
                select(ClinicClosure).where(ClinicClosure.closure_date >= today).order_by(ClinicClosure.closure_date))},
            "leaves": [
                {"doctor_id": x.doctor_id, "leave_date": x.leave_date.isoformat(), "reason": x.reason}
                for x in s.scalars(select(DoctorLeave).where(DoctorLeave.leave_date >= today))],
            "schedules": {d.id: [
                {"weekday": w.weekday, "is_working": w.is_working, "start_time": hhmm(w.start_time),
                 "last_slot": hhmm(w.last_slot), "break_start": hhmm(w.break_start), "break_end": hhmm(w.break_end)}
                for w in sorted(d.schedules, key=lambda w: w.weekday)] for d in s.scalars(select(Doctor))},
            "doctors": {d.id: [d.display_name, d.remark_tag, d.active] for d in s.scalars(select(Doctor))},
            "services": {x.code: [x.name, x.can_be_third, x.may_need_1h, x.ai_can_book, x.treatment_group, x.active]
                         for x in s.scalars(select(Service))},
            "slots": {"max_per_slot": settings.max_per_slot, "max_per_slot_for_ai": settings.max_per_slot_for_ai},
            "note": settings.reminder_note,
            "accounts": sorted(s.scalars(select(Staff.username).where(Staff.active))),
            "sent_days": sorted({d.isoformat() for d in s.scalars(select(Reminder.appointment_date).where(
                Reminder.appointment_date > today, Reminder.status == ReminderStatus.OPENED))}),
        }


def b_list(day: str | None) -> dict:
    """B 的 Reminders 页面那份名单（B 自己算的，只读 GPiS）。"""
    from app.api.reminders import get_reminder_source, preview
    from app.config import get_reminder_text, get_whatsapp_settings
    from app.db.session import new_session

    with new_session() as s:
        return preview(date.fromisoformat(day) if day else None, s, get_reminder_source(),
                       get_whatsapp_settings(), get_reminder_text()).model_dump(mode="json")


def read() -> int:
    from app.config import get_reminder_text

    text, b = get_reminder_text(), read_b()
    print("  诊所名字 1 (name)    : " + text.clinic_name)
    print("  诊所名字 2 (name EN) : " + text.clinic_name_en)
    print("  分行 3 (branch)      : " + text.branch)
    print()
    print("下面的不用记，第 3 步会自动抄过去（这里只是数目）：")
    print(f"  NO WA 号码 {len(b['no_wa'])}，休息日 {len(b['closures'])}，医生请假 {len(b['leaves'])}，"
          f"Extra note {'有' if b['note'] else '没有'}，已经发过提醒的日子：{', '.join(b['sent_days']) or '没有'}")
    return 0


class Report:
    def __init__(self):
        self.problems: list[str] = []

    def ok(self, text: str) -> None:
        print("  [OK] " + text)

    def look(self, text: str) -> None:
        print("  [!!] " + text)
        self.problems.append(text)


def _times(days: list[dict]) -> list[dict]:
    """A 回的时间可能是 09:00:00，写法统一之后才比。"""
    return [{k: (v[:5] if isinstance(v, str) else v) for k, v in d.items()} for d in days]


def copy_settings(a: A, b: dict, r: Report) -> None:
    # 休息日
    there = {c["closure_date"] for c in a.call("GET", "/api/closures")}
    added = [d for d in b["closures"] if d not in there]
    for d in added:
        a.call("POST", "/api/closures", {"closure_date": d, "reason": b["closures"][d]})
    r.ok(f"休息日：加了 {len(added)} 天，本来就有 {len(b['closures']) - len(added)} 天")
    extra = sorted(there - set(b["closures"]))
    if extra:
        r.look("A 有、B 没有的休息日（B 之前删掉的？在 A 的 Settings 看要不要删）：" + ", ".join(extra))

    # 医生、排班、请假
    a_doctors = {d["id"]: [d["display_name"], d["remark_tag"], d["active"]] for d in a.call("GET", "/api/doctors")}
    changed = 0
    for doctor, days in b["schedules"].items():
        if doctor in a_doctors and len(days) == 7:
            path = f"/api/doctors/{urllib.parse.quote(doctor, safe='')}/schedule"
            if _times(a.call("GET", path)) != _times(days):
                a.call("PUT", path, days)
                changed += 1
    r.ok(f"医生的上班时间：改了 {changed} 位，其他一样")
    if a_doctors != b["doctors"]:
        r.look("医生的名单不一样：在 A 的 Settings 对一次")
    leaves = {(x["doctor_id"], x["leave_date"]) for x in a.call("GET", "/api/leaves")}
    new = [x for x in b["leaves"] if (x["doctor_id"], x["leave_date"]) not in leaves and x["doctor_id"] in a_doctors]
    for x in new:
        a.call("POST", "/api/leaves", x)
    r.ok(f"医生请假：加了 {len(new)} 天")

    # 疗程、每格人数
    a_services = {x["code"]: [x["name"], x["can_be_third"], x["may_need_1h"], x["ai_can_book"], x["treatment_group"],
                              x["active"]] for x in a.call("GET", "/api/services")}
    if a_services != b["services"]:
        r.look("疗程代码不一样：在 A 的 Settings 对一次")
    settings = a.call("GET", "/api/settings")
    if any(settings[k] != v for k, v in b["slots"].items()):
        a.call("PATCH", "/api/settings", b["slots"])
        r.ok("每格人数：照 B 改了")

    # 提醒最后加的那段话
    note = a.call("GET", "/api/reminders")["note"]["text"]
    if b["note"] and not note:
        a.call("PUT", "/api/reminders/note", {"text": b["note"]})
        r.ok("Extra note：抄过去了")
    elif b["note"] != note:
        r.look("A 已经有自己的 Extra note，和 B 的不一样：没有动，在 Reminders 页面看一次")

    # NO WA：只印数目
    for phone in b["no_wa"]:
        a.call("PUT", "/api/reminders/opt-out", {"phone": phone, "opted_out": True})
    r.ok(f"NO WA 号码：{len(b['no_wa'])} 个")

    missing = sorted(set(b["accounts"]) - {x["username"] for x in a.call("GET", "/api/staff") if x["active"]})
    if missing:
        r.look("A 还没有这些员工帐号，要在 Staff accounts 自己加（密码不能抄）：" + ", ".join(missing))


def copy_sent(a: A, days: list[str], r: Report) -> None:
    """以后的预约，B 已经发过提醒的：在 A 也记成发过，病人才不会收到两次。只是记录，不会再发。"""
    done = already = 0
    look: list[str] = []
    for day in days:
        on_a = {g["phone"]: g["record"] for g in a.call("GET", f"/api/reminders?date={day}")["ready"]}
        b = b_list(day)
        for g in b["ready"] + b["needs_staff"]:
            record = g["record"]
            if not record or record["status"] != "OPENED":
                continue
            if on_a.get(g["phone"]):
                already += 1
            elif record["changed"] or g["phone"] not in on_a:
                look.append(day)
            else:
                try:
                    a.call("POST", "/api/reminders/opened", {"date": day, "phone": g["phone"]})
                    done += 1
                except ApiError:
                    look.append(day)
    r.ok(f"已经发过的提醒：在 A 记下 {done} 个，本来就有 {already} 个")
    if look:
        r.look(f"{len(look)} 个发过之后 GPiS 改过，A 上没有记成发过，再发之前先看 B 的旧系统。日期：{', '.join(sorted(set(look)))}")


def compare(a: A, r: Report) -> None:
    """同一份 GPiS，两边的名单要一模一样（包括消息，所以诊所名字打错也看得到）。"""
    mine, theirs = b_list(None), a.call("GET", "/api/reminders")

    def ids(g):
        return (g["date"], tuple(sorted(i for ln in g["lines"] for i in ln["appointment_ids"])))

    for name, label in (("ready", "Ready"), ("needs_staff", "Needs staff")):
        x, y = {ids(g): g for g in mine[name]}, {ids(g): g for g in theirs[name]}
        text = f"{label}：B {len(x)} 个，A {len(y)} 个"
        if x.keys() != y.keys():
            r.look(text + "，不是同一批预约（GPiS 刚好有人在改的话，再跑一次）")
        elif name == "ready" and any(x[k]["message"] != y[k]["message"] for k in x):
            r.look(text + "，预约一样，但是消息的字不一样：诊所名字可能打错，在 A 再跑第 2 步")
        else:
            r.ok(text + "，一样")
    if theirs["source"] != mine["source"] or not theirs["production"]:
        r.look(f"资料来源：B 是 {mine['source']}，A 是 {theirs['source']}")


def copy(a: A, username: str, password: str) -> int:
    try:
        me = a.call("POST", "/api/auth/login", {"username": username, "password": password})
    except ApiError as e:
        print({401: "  帐号或密码不对。", 429: "  密码错太多次，等 15 分钟再试。"}.get(e.status, f"  登入不了：{e}"))
        return 2
    if me["role"] != "ADMIN":
        print("  要用 ADMIN 的帐号。")
        return 2
    r = Report()
    try:
        b = read_b()
        copy_settings(a, b, r)
        copy_sent(a, b["sent_days"], r)
        print("\n对照 B 和 A 的提醒名单：")
        compare(a, r)
    finally:
        a.call("POST", "/api/auth/logout")
    return 3 if r.problems else 0


def main(argv: list[str]) -> int:
    backend = Path(argv[0]).resolve()
    sys.path.insert(0, str(backend))
    if argv[1] == "read":
        return read()
    a = A(f"https://{argv[2]}:8000", argv[3])
    for _ in range(3):
        username = input("A 的 ADMIN 帐号（直接按 Enter = admin）：").strip() or "admin"
        ask = getpass.getpass if sys.stdin.isatty() else input      # input：自动测试用
        code = copy(a, username, ask("密码（打的时候看不到，是正常的）："))
        if code != 2:
            return code
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as e:  # noqa: BLE001  只印种类和 API 的原因：完整的错误可能有病人资料、连接字符串
        reason = str(e) if isinstance(e, (ApiError, urllib.error.URLError)) else ""
        detail = getattr(e, "detail", "")
        print(f"  失败：{type(e).__name__} {reason or detail}")
        sys.exit(1)
