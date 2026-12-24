"""线上测试版（Render + Neon，D87）启动前的检查和准备。步骤见 docs/online-test.md。

Dockerfile 每次启动都先跑：python -m app.online
1. 检查设定：只能用假资料、登录保护要打开。不对就停下来，说明哪一个要改（不印出任何密码、token）。
2. alembic upgrade head、诊所设置（seed）、第一个 ADMIN 账号、假的对话和请求。全部可以重复跑，不会盖掉改过的资料。

免费的 Render 没有终端机，所以这些不能像电脑 B 那样自己打指令。
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import hash_password
from .config import cookie_secure, get_whatsapp_settings, login_limit_enabled, reminder_source_name
from .db.models import Conversation, Staff, StaffRole

MIN_ADMIN_PASSWORD = 12         # 放上公网：比平常的 8 个字长
DEFAULT_ADMIN = "admin"
_WHATSAPP = ("WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_ACCESS_TOKEN",
             "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_ALLOWED_RECIPIENTS")


def problems(env: Mapping[str, str] = os.environ) -> list[str]:
    """一定要先改好才能启动的设定。空的 = 可以。"""
    out: list[str] = []
    if reminder_source_name() != "demo":
        out.append("REMINDER_SOURCE 要是 demo：线上测试版只能用假资料")
    if env.get("GPIS_CONNECTION_STRING", "").strip():
        out.append("GPIS_CONNECTION_STRING 要删掉：线上测试版不能连 GPiS")
    if get_whatsapp_settings().allowed_recipients is None:
        out.append("WHATSAPP_ALLOWED_RECIPIENTS 不能是 *：只填自己的测试手机号码")
    if not cookie_secure():
        out.append("COOKIE_SECURE 要是 true")
    if not login_limit_enabled():
        out.append("LOGIN_LIMIT 要是 on")
    if not env.get("DATABASE_URL", "").strip():
        out.append("没有填 DATABASE_URL（Neon 的 connection string）")
    if len(env.get("ONLINE_ADMIN_PASSWORD", "")) < MIN_ADMIN_PASSWORD:
        out.append(f"ONLINE_ADMIN_PASSWORD 要至少 {MIN_ADMIN_PASSWORD} 个字")
    return out


def not_ready_yet(env: Mapping[str, str] = os.environ) -> list[str]:
    """还没填、但网页照样能开的设定（可以先看网页，之后再接 WhatsApp 和 AI）。"""
    out = [f"{name} 还没填：WhatsApp 还不能用" for name in _WHATSAPP if not env.get(name, "").strip()]
    if not env.get("ANTHROPIC_API_KEY", "").strip():
        out.append("ANTHROPIC_API_KEY 还没填：AI 不会回复，消息会转给员工")
    return out


def ensure_admin(session: Session, env: Mapping[str, str] = os.environ) -> bool:
    """没有这个账号才建。已经有的不动：在网页上改过的密码不会被盖掉。"""
    username = (env.get("ONLINE_ADMIN_USERNAME", "").strip() or DEFAULT_ADMIN).lower()
    if session.scalars(select(Staff).where(Staff.username == username)).first() is not None:
        return False
    session.add(Staff(username=username, name=username, role=StaffRole.ADMIN,
                      password_hash=hash_password(env["ONLINE_ADMIN_PASSWORD"])))
    session.flush()
    return True


def fill(session: Session, env: Mapping[str, str] = os.environ) -> None:
    from .db.demo import add_demo_data
    from .db.seed import seed
    from .reminders import clinic_today

    seed(session)
    if ensure_admin(session, env):
        print("建好了 ADMIN 账号。")
    if not session.scalar(select(func.count()).select_from(Conversation)):
        add_demo_data(session, clinic_today())
        print("放进了假的对话和预约请求。")


def main() -> int:
    if found := problems():
        print("设定不对，没有启动：", *found, sep="\n  - ")
        return 1
    for line in not_ready_yet():
        print("提醒：", line)

    from alembic import command
    from alembic.config import Config

    from .db.session import new_session

    command.upgrade(Config(str(Path(__file__).resolve().parent.parent / "alembic.ini")), "head")
    with new_session() as session:
        fill(session)
        session.commit()
    print(f"线上测试版准备好了（{datetime.now():%Y-%m-%d %H:%M}）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
