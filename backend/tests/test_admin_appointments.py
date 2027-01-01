"""Admin API：预约总览（GET /api/appointments，D86）。假的 GPiS、假名字、假号码。"""

from datetime import date, time

import pytest

from app.api.reminders import get_reminder_source
from app.db.appointment_requests import cancel_request, create_appointment_request
from app.db.customers import create_customer
from app.db.seed import seed
from app.gpis import NotReadOnlyError
from app.main import app
from app.reminders import ReminderAppointment
from tests.database import PASSWORD, add_staff

FRI = date(2026, 10, 9)
PARAMS = {"from": "2026-10-09", "to": "2026-10-09"}


class FakeSource:
    label, is_production = "GPiS_Dev", False

    def __init__(self, rows=(), error=None):
        self.rows, self.error, self.calls = list(rows), error, []

    def reminder_appointments(self, first, last):
        self.calls.append((first, last))
        if self.error:
            raise self.error
        return self.rows


def row(i, slot, status="Confirmed", name="Demo Patient A", doctor="PHANG", remarks="S+P (P)", phone="012-000 0001"):
    return ReminderAppointment(i, FRI, slot, doctor, status, 5000 + i, name, phone, remarks)


@pytest.fixture
def amy(session, client_for):
    seed(session)
    add_staff(session, "amy", password=PASSWORD)
    return client_for("amy")


def use(source):
    app.dependency_overrides[get_reminder_source] = lambda: source
    return source


def request(session, name="Demo Kid", day=FRI, slot=time(10), **kw):
    return create_appointment_request(session, create_customer(session, name, "60120000009"), "S+P",
                                      preferred_date=day, preferred_slot=slot, **kw)


def test_needs_login(session, client_for):
    assert client_for().get("/api/appointments").status_code == 401


def test_rows_look_like_gpis(amy):
    """照 GPiS 显示：取消的、00:00 的也在，名字、号码、Remarks 是原文（数目才对得上 GPiS）。"""
    src = use(FakeSource([
        row(2, "10:30", "Canceled", "DEMO B(P)", "goh ", "ISSUE C 21 (P)*C", "+65 9123 4567"),
        row(1, "09:00"),
        row(3, "00:00", remarks="REMIND PT STO"),
        row(4, None, status=None, name=None, doctor=None, remarks=None, phone=None),
    ]))
    r = amy.get("/api/appointments", params=PARAMS)
    body = r.json()
    assert src.calls == [(FRI, FRI)]
    assert (body["source"], body["production"], body["undated_requests"]) == ("GPiS_Dev", False, 0)
    assert [(x["time"], x["patient_name"], x["doctor_name"], x["status"], x["remarks"], x["phone"])
            for x in body["rows"]] == [
        (None, "", "", "", "", ""),
        ("00:00", "Demo Patient A", "PHANG", "Confirmed", "REMIND PT STO", "012-000 0001"),
        ("09:00", "Demo Patient A", "PHANG", "Confirmed", "S+P (P)", "012-000 0001"),
        ("10:30", "DEMO B(P)", "GOH", "Canceled", "ISSUE C 21 (P)*C", "+65 9123 4567"),
    ]
    assert r.headers["cache-control"] == "no-store"


def test_off_day_records_are_marked(amy):
    use(FakeSource([row(1, "09:00"), row(2, "10:00", remarks="Dr off  day")]))
    rows = amy.get("/api/appointments", params=PARAMS).json()["rows"]
    assert [x["is_off_day"] for x in rows] == [False, True]


def test_only_pending_requests_are_added(amy, session):
    use(FakeSource([row(1, "09:30"), row(2, "10:30")]))
    r = request(session, doctor_id="PHANG", notes="Coming with sibling")
    cancel_request(session, request(session, "Demo Cancelled"), None)
    request(session, "Demo Other Day", date(2026, 10, 10))
    request(session, "Demo No Date", None, None)
    body = amy.get("/api/appointments", params=PARAMS).json()
    assert [x["key"] for x in body["rows"]] == ["gpis-1", f"request-{r.id}", "gpis-2"]
    assert body["rows"][1] == {
        "key": f"request-{r.id}", "kind": "REQUEST", "date": "2026-10-09", "time": "10:00",
        "patient_name": "Demo Kid", "doctor_id": "PHANG", "doctor_name": "PHANG", "status": "PENDING",
        "remarks": "S+P · Coming with sibling", "phone": "+60120000009", "is_off_day": False,
    }
    assert body["undated_requests"] == 1


def test_default_is_today(amy, monkeypatch):
    monkeypatch.setattr("app.api.appointments.clinic_today", lambda: FRI)
    src = use(FakeSource())
    assert amy.get("/api/appointments").json()["first"] == "2026-10-09"
    assert src.calls == [(FRI, FRI)]


@pytest.mark.parametrize("first, last, status", [
    ("2026-10-09", "2026-10-08", 422),
    ("2026-01-01", "2026-04-02", 200),      # 92 天
    ("2026-01-01", "2026-04-03", 422),
])
def test_date_range(amy, first, last, status):
    src = use(FakeSource())
    assert amy.get("/api/appointments", params={"from": first, "to": last}).status_code == status
    assert len(src.calls) == (status == 200)


def test_view_only(amy):
    use(FakeSource())
    for method in ("post", "put", "patch", "delete"):
        assert getattr(amy, method)("/api/appointments").status_code == 405


def test_gpis_errors(amy):
    use(FakeSource(error=RuntimeError("DRIVER=...;PWD=secret")))
    r = amy.get("/api/appointments", params=PARAMS)
    assert r.status_code == 503 and r.json()["detail"] == "Cannot read GPiS. See the server log."
    use(FakeSource(error=NotReadOnlyError("not read-only")))
    assert amy.get("/api/appointments", params=PARAMS).json()["detail"] == "not read-only"
