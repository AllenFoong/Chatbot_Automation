"""把「不要提醒」（NO WA，D55）的号码打进来：python -m app.no_wa <自己的用户名>

从电脑 B 换到电脑 A（D93）时用：看着 B 的画面一个一个打，病人的号码不用经过档案、网盘或 USB。
一行一个号码，打完直接按 Enter。已经有的再打一次也没关系。
"""

from __future__ import annotations

import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db.models import Staff
from .db.reminders import opted_out_phones, set_opt_out
from .db.session import new_session
from .phone import normalize_phone


def add(session: Session, raw: str, staff: Staff) -> bool:
    phone = normalize_phone(raw)
    if phone is None:
        return False
    set_opt_out(session, phone, True, staff)
    return True


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("用法：python -m app.no_wa <自己的用户名>")
        return 1
    with new_session() as session:
        staff = session.scalars(select(Staff).where(Staff.username == argv[0].strip().lower())).one_or_none()
        if staff is None:
            print(f"没有 {argv[0]!r} 这个帐号")
            return 1
        while raw := input("号码（打完直接按 Enter）：").strip():
            if add(session, raw, staff):
                session.commit()
                print("  记下了")
            else:
                print("  不是电话号码，没有记")
        print(f"现在一共 {len(opted_out_phones(session))} 个号码不提醒")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
