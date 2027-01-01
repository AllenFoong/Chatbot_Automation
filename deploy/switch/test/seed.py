"""换机程序的测试资料（假的）：python seed.py <backend 文件夹> b|a|check"""

import sys
from datetime import date, timedelta

sys.path.insert(0, sys.argv[1])

from sqlalchemy import select  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.db import models as m  # noqa: E402
from app.db.reminders import opted_out_phones, record_opened, set_opt_out  # noqa: E402
from app.db.session import new_session  # noqa: E402

OWN = "60120000001"       # 假资料里可以打开的那个号码（WHATSAPP_ALLOWED_RECIPIENTS）
NO_WA = {"60123456789", "60198765432"}
day = date.today() + timedelta(days=1)
closed = date.today() + timedelta(days=40)
leave = date.today() + timedelta(days=50)

with new_session() as s:
    if sys.argv[2] in ("a", "b"):
        staff = m.Staff(username="admin", name="Admin", role=m.StaffRole.ADMIN, password_hash=hash_password("Fake-pass-123"))
        s.add(staff)
        s.flush()
    if sys.argv[2] == "b":
        sys.path.insert(0, __file__.rsplit("test", 1)[0] + "files")
        s.add(m.Staff(username="only-on-b", name="X", password_hash=hash_password("Fake-pass-123")))
        s.add(m.ClinicClosure(closure_date=closed, reason="Clinic trip"))
        s.add(m.DoctorLeave(doctor_id="GOH", leave_date=leave, reason="Leave"))
        s.get(m.ClinicSettings, 1).reminder_note = "Feel free to pay cash 现金也可以"
        row = s.get(m.DoctorSchedule, ("GOH", 1))
        row.is_working, row.start_time, row.last_slot, row.break_start, row.break_end = False, None, None, None, None
        for p in NO_WA:
            set_opt_out(s, p, True, staff)
        s.commit()
        # 员工在 B 已经按过 Open in WhatsApp（名单每一天都有 OWN）
        from b_switch import b_list
        days = {g["date"]: g for g in b_list(None)["ready"] if g["phone"] == OWN}
        for d, g in days.items():
            ids = {i for ln in g["lines"] for i in ln["appointment_ids"]}
            record_opened(s, date.fromisoformat(d), OWN, g["message"], ids, staff)
        assert days
    if sys.argv[2] == "check":
        assert set(opted_out_phones(s)) == NO_WA
        assert s.get(m.ClinicClosure, closed).reason == "Clinic trip"
        assert s.get(m.DoctorLeave, ("GOH", leave))
        assert s.get(m.ClinicSettings, 1).reminder_note == "Feel free to pay cash 现金也可以"
        assert not s.get(m.DoctorSchedule, ("GOH", 1)).is_working
        sent = list(s.scalars(select(m.Reminder)))
        assert sent and all(r.wa_phone == OWN and r.status == "OPENED" for r in sent)
        assert "测试诊所" in sent[0].body and "Test Clinic" in sent[0].body
        print("check OK")
    s.commit()
