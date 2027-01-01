"""预约总览（D86）：像 GPiS 的 Appointment System 那样的表格，只用来看。

- 只有 GET：不改 GPiS，也不改本系统的资料。GPiS 用提醒名单同一条 SELECT（gpis.REMINDER_SQL），帐号的权限不用改。
- 一行 = GPiS 的一个预约，全部照 GPiS 显示（包括取消的、00:00 的提醒、OFF DAY），数目才对得上；
  再加上本系统还在 PENDING 的请求（AI 收到、员工还没确认）。确认了的请求在 GPiS 里已经有，不重复列。
- 回应里有名字、号码、Remarks：员工在 GPiS 本来就看得到；只在 Admin Platform 上显示，不写日志。没有 NRIC（D44）。
- 按名字、医生、状态筛选在网页上做：名字、号码不会出现在网址和日志里。
"""

from __future__ import annotations

import datetime as dt
import logging
from datetime import datetime, timedelta, timezone
from enum import StrEnum

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from ..auth import current_staff
from ..availability import parse_slot
from ..db.models import AppointmentRequest, Doctor, RequestStatus
from ..db.session import get_session
from ..gpis import WrongDatabaseError
from ..note_rules import get_note_rules
from ..reminders import ReminderAppointment, ReminderSource, clinic_today
from .reminders import get_reminder_source

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/appointments", tags=["appointments"], dependencies=[Depends(current_staff)])

MAX_DAYS = 92       # 一次最多看三个月：不要一次把 GPiS 十万条预约全部读出来


class RowKind(StrEnum):
    GPIS = "GPIS"
    REQUEST = "REQUEST"      # 本系统的请求，还没录入 GPiS


class AppointmentRow(BaseModel):
    key: str
    kind: RowKind
    date: dt.date
    time: str | None         # "10:00"；看不懂的时段照 GPiS 的原文
    patient_name: str
    doctor_id: str
    doctor_name: str
    status: str              # GPiS 的原文；请求 = "PENDING"
    remarks: str             # 请求 = 疗程代码 + 备注
    is_off_day: bool         # 医生休息的记录，不是病人（照 note_rules.toml）
    phone: str               # 照 GPiS 的写法；请求 = +60…


class AppointmentListOut(BaseModel):
    first: dt.date
    last: dt.date
    source: str
    production: bool
    read_at: datetime
    rows: list[AppointmentRow]
    undated_requests: int    # 没有日期的 PENDING 请求：表格放不进去，只写数目


def _text(value: str | None) -> str:
    return " ".join((value or "").split())


def _time(raw: str | None) -> str | None:
    minutes = parse_slot(raw)
    if minutes is None:
        return _text(raw) or None
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _gpis_row(a: ReminderAppointment, doctor_names: dict[str, str]) -> AppointmentRow:
    doctor = _text(a.doctor_id).upper()
    return AppointmentRow(
        key=f"gpis-{a.appointment_id}", kind=RowKind.GPIS, date=a.appointment_date, time=_time(a.time_slot),
        patient_name=_text(a.contact_name), doctor_id=doctor, doctor_name=doctor_names.get(doctor, doctor),
        status=_text(a.status), remarks=_text(a.remarks), phone=_text(a.hp_no),
        is_off_day=get_note_rules().is_off_day(a.remarks),
    )


def _request_row(r: AppointmentRequest, doctor_names: dict[str, str]) -> AppointmentRow:
    phone = r.customer.phone or (r.conversation.wa_contact.wa_phone if r.conversation else None)
    return AppointmentRow(
        key=f"request-{r.id}", kind=RowKind.REQUEST, date=r.preferred_date,
        time=r.preferred_slot.strftime("%H:%M") if r.preferred_slot else None,
        patient_name=r.customer.name, doctor_id=r.doctor_id or "",
        doctor_name=doctor_names.get(r.doctor_id, r.doctor_id) if r.doctor_id else "",
        status=r.status.value, remarks=" · ".join(filter(None, (r.service_code, _text(r.notes)))),
        phone=f"+{phone}" if phone else "", is_off_day=False,
    )


@router.get("", response_model=AppointmentListOut)
def list_appointments(
    first: dt.date | None = Query(None, alias="from", description="第一天；不填 = 今天"),
    last: dt.date | None = Query(None, alias="to", description="最后一天（包括）；不填 = 和第一天一样"),
    session: Session = Depends(get_session),
    source: ReminderSource = Depends(get_reminder_source),
) -> AppointmentListOut:
    first = first or clinic_today()
    last = last or first
    if last < first:
        raise HTTPException(status_code=422, detail="The end date is before the start date.")
    if last - first >= timedelta(days=MAX_DAYS):
        raise HTTPException(status_code=422, detail=f"Choose at most {MAX_DAYS} days.")

    read_at = datetime.now(timezone.utc)
    # 先读本系统、后读 GPiS：中间员工刚好确认了一个请求，最多多显示一行，不会两边都没有
    try:
        doctor_names = {d.id: d.display_name for d in session.scalars(select(Doctor))}
        pending = session.scalars(
            select(AppointmentRequest)
            .options(selectinload(AppointmentRequest.customer), selectinload(AppointmentRequest.conversation))
            .where(AppointmentRequest.status == RequestStatus.PENDING,
                   AppointmentRequest.preferred_date.between(first, last))
        ).all()
        undated = session.scalar(
            select(func.count()).select_from(AppointmentRequest)
            .where(AppointmentRequest.status == RequestStatus.PENDING, AppointmentRequest.preferred_date.is_(None))
        )
        rows = [_request_row(r, doctor_names) for r in pending]
    except SQLAlchemyError as e:
        log.exception("读取本系统的预约请求失败")
        raise HTTPException(status_code=503, detail="Cannot read the appointment requests. See the server log.") from e

    try:
        rows += [_gpis_row(a, doctor_names) for a in source.reminder_appointments(first, last)]
    except WrongDatabaseError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:  # 不把连接字符串或 driver 的详细错误回给调用方
        log.exception("读取 GPiS 失败")
        raise HTTPException(status_code=503, detail="Cannot read GPiS. See the server log.") from e

    rows.sort(key=lambda r: (r.date, r.time or "", r.doctor_id, r.patient_name, r.key))
    log.info("预约总览：%s 到 %s，%d 行", first, last, len(rows))
    return AppointmentListOut(first=first, last=last, source=source.label, production=source.is_production,
                              read_at=read_at, rows=rows, undated_requests=undated or 0)
