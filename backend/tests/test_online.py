"""线上测试版（Render + Neon，D87）：设定检查、准备资料、合起来的入口、登录次数限制。全部假资料。"""

from __future__ import annotations

import json
from datetime import date

import pytest
from sqlalchemy import func, select

from app import login_limit, main, online
from app.config import database_url_for_app, get_whatsapp_settings
from app.db.models import Conversation, Service, Staff, StaffRole
from app.db.session import get_session
from app.gpis import GpisReader
from app.login_limit import MAX_PER_USERNAME, MAX_TOTAL, WINDOW_SECONDS, LoginLimiter, TooManyAttempts
from app.reminder_demo import DemoReminderSource
from tests.database import PASSWORD, add_staff
from tests.test_whatsapp import NUMBER_ID, PHONE, SETTINGS, payload, sign, text

ADMIN_PASSWORD = "a-long-test-password"
GOOD = {
    "REMINDER_SOURCE": "demo", "COOKIE_SECURE": "true", "LOGIN_LIMIT": "on",
    "DATABASE_URL": "postgresql://u:p@ep-x.neon.tech/db", "ONLINE_ADMIN_PASSWORD": ADMIN_PASSWORD,
    "WHATSAPP_ALLOWED_RECIPIENTS": PHONE,
}


@pytest.fixture
def env(monkeypatch):
    for name in ("GPIS_CONNECTION_STRING", "ONLINE_ADMIN_USERNAME", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in GOOD.items():
        monkeypatch.setenv(name, value)
    main._default_reader.cache_clear()
    monkeypatch.setattr(login_limit, "_limiter", LoginLimiter())
    yield monkeypatch
    main._default_reader.cache_clear()


# ---------- 设定检查 ----------

def test_good_settings_can_start(env):
    assert online.problems() == []


@pytest.mark.parametrize("name, value", [
    ("REMINDER_SOURCE", "gpis"), ("GPIS_CONNECTION_STRING", "DRIVER=x"), ("WHATSAPP_ALLOWED_RECIPIENTS", "*"),
    ("COOKIE_SECURE", "false"), ("LOGIN_LIMIT", "off"), ("DATABASE_URL", ""), ("ONLINE_ADMIN_PASSWORD", "short"),
])
def test_unsafe_settings_do_not_start(env, capsys, name, value):
    env.setenv(name, value)
    assert len(online.problems()) == 1 and name in online.problems()[0]
    assert online.main() == 1                       # 停在这里，没有碰数据库
    assert ADMIN_PASSWORD not in capsys.readouterr().out


def test_can_start_before_whatsapp_and_ai_are_filled_in(env):
    env.setenv("WHATSAPP_ALLOWED_RECIPIENTS", "")
    assert online.problems() == []
    assert any("ANTHROPIC_API_KEY" in line for line in online.not_ready_yet())
    assert any("WHATSAPP_ALLOWED_RECIPIENTS" in line for line in online.not_ready_yet())


@pytest.mark.parametrize("given, used", [
    ("postgresql://u:p@ep-cool-1-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
     "postgresql+psycopg://u:p@ep-cool-1.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"),
    ("postgres://u:p@ep-cool-1.ap-southeast-1.aws.neon.tech/neondb",
     "postgresql+psycopg://u:p@ep-cool-1.ap-southeast-1.aws.neon.tech/neondb"),
    # 电脑 B、开发电脑的写法：不变
    ("postgresql+psycopg://chatbot:x-pooler.y@localhost:5432/chatbot_dev",
     "postgresql+psycopg://chatbot:x-pooler.y@localhost:5432/chatbot_dev"),
])
def test_neon_url_works_as_pasted(given, used):
    assert database_url_for_app(given) == used


# ---------- 准备资料 ----------

def test_fill_twice_keeps_what_was_changed(env, session):
    online.fill(session)
    admin = session.scalars(select(Staff).where(Staff.username == "admin")).one()
    assert admin.role == StaffRole.ADMIN
    conversations = session.scalar(select(func.count()).select_from(Conversation))
    assert conversations == 4 and session.get(Service, "S+P") is not None
    admin.password_hash = "changed on the website"
    session.flush()

    online.fill(session)                            # 每次叫醒都会再跑一次
    assert admin.password_hash == "changed on the website"
    assert session.scalar(select(func.count()).select_from(Conversation)) == conversations


# ---------- 没有 GPiS 时的空档 ----------

def test_slots_use_fake_data_without_gpis(env):
    source = main._default_reader()
    assert isinstance(source, DemoReminderSource)
    friday = date(2027, 1, 8)
    slots = [a.time_slot for a in source.appointments_for(friday, "phang")]
    assert "10:00" in slots and "10:30" not in slots        # 10:30 是 GOH 的
    assert "15:30" not in slots                             # 取消的不算


def test_a_pc_with_gpis_still_reads_gpis(env):
    env.setenv("GPIS_CONNECTION_STRING", "DRIVER=x")
    assert isinstance(main._default_reader(), GpisReader)
    main._default_reader.cache_clear()
    env.delenv("GPIS_CONNECTION_STRING")
    env.setenv("REMINDER_SOURCE", "gpis")
    with pytest.raises(RuntimeError):                       # 忘了设定 GPiS：照旧报错，不会偷偷用假资料
        main._default_reader()


# ---------- 合起来的入口 ----------

@pytest.fixture
def site(env, session):
    from fastapi.testclient import TestClient

    from app.online_main import app

    def use_test_session():
        yield session

    app.dependency_overrides[get_session] = use_test_session
    app.dependency_overrides[get_whatsapp_settings] = lambda: SETTINGS
    main.app.dependency_overrides[get_session] = use_test_session
    with TestClient(app, base_url="https://test.example") as client:
        yield client
    app.dependency_overrides.clear()
    main.app.dependency_overrides.clear()


@pytest.mark.parametrize("path", ["/availability?date=2027-01-08&doctor=PHANG&service=C/UP", "/docs", "/redoc",
                                  "/openapi.json"])
def test_nothing_useful_without_logging_in(site, path):
    assert site.get(path).status_code == 404
    assert site.get("/api/conversations").status_code == 401


def test_webhook_and_admin_api_on_one_address(site, session):
    assert site.get("/health").json() == {"status": "ok"}
    r = site.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": SETTINGS.verify_token,
                                     "hub.challenge": "42"})
    assert r.text == "42"
    body = json.dumps(payload([text("wamid.online")], phone_number_id=NUMBER_ID)).encode()
    assert site.post("/webhook", content=body).status_code == 401       # 没有 Meta 的签名
    assert site.post("/webhook", content=body, headers={"X-Hub-Signature-256": sign(body)}).status_code == 200

    add_staff(session, "amy", password=PASSWORD)
    r = site.post("/api/auth/login", json={"username": "amy", "password": PASSWORD})
    assert r.status_code == 200 and "secure" in r.headers["set-cookie"].lower()
    r = site.get("/api/conversations")
    assert len(r.json()) == 1
    assert r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]


def test_does_not_start_with_unsafe_settings(env):
    from fastapi.testclient import TestClient

    from app.online_main import app

    env.setenv("REMINDER_SOURCE", "gpis")
    with pytest.raises(RuntimeError, match="REMINDER_SOURCE"), TestClient(app):
        pass


# ---------- 登录次数限制 ----------

def test_too_many_wrong_logins(site, session):
    add_staff(session, "amy", password=PASSWORD)
    add_staff(session, "ben", password=PASSWORD)
    login = lambda name, password: site.post("/api/auth/login", json={"username": name, "password": password})  # noqa: E731
    for _ in range(MAX_PER_USERNAME):
        assert login("Amy ", "wrong").status_code == 401
    r = login("amy", PASSWORD)
    assert r.status_code == 429 and "Too many wrong logins" in r.json()["detail"] and int(r.headers["retry-after"]) > 0
    assert login("ben", PASSWORD).status_code == 200        # 别人照样可以登录


def test_no_limit_when_switched_off(env, session, client_for):
    env.setenv("LOGIN_LIMIT", "off")                        # 电脑 B、开发电脑：没有这个设定 = off
    env.setenv("COOKIE_SECURE", "false")
    add_staff(session, "amy", password=PASSWORD)
    session.commit()                                        # 登录失败会 rollback，账号要先存好
    client = client_for()
    for _ in range(MAX_PER_USERNAME + 2):
        assert client.post("/api/auth/login", json={"username": "amy", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "amy", "password": PASSWORD}).status_code == 200


def test_limit_for_the_whole_site_and_time_window():
    now = [0.0]
    limiter = LoginLimiter(clock=lambda: now[0])
    for i in range(MAX_TOTAL):
        with limiter.attempt(f"user{i}") as failed:
            failed()
    with pytest.raises(TooManyAttempts), limiter.attempt("someone else"):
        pass
    now[0] = WINDOW_SECONDS
    with limiter.attempt("someone else"):
        pass
