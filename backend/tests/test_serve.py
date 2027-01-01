"""电脑 A 当主机、电脑 B 用浏览器打开（D94）：app/serve.py、make_cert.py、no_wa.py。"""

import ssl
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import make_cert, serve
from app.db.reminders import opted_out_phones
from app.no_wa import add
from tests.database import add_staff

A, B = "192.168.1.20", "192.168.1.21"


@pytest.fixture
def lan_env(monkeypatch, tmp_path):
    monkeypatch.setenv("LAN_CERT_DIR", str(tmp_path))
    monkeypatch.setenv("LAN_ADDRESS", A)
    monkeypatch.setenv("LAN_CLIENTS", B)
    return tmp_path


@pytest.fixture
def uvicorn_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(serve.uvicorn, "run", lambda app, **kw: calls.append((app, kw)))
    return calls


def test_without_lan_clients_only_this_computer(monkeypatch, uvicorn_calls):
    monkeypatch.delenv("LAN_CLIENTS", raising=False)
    assert serve.main() == 0
    [(app, kw)] = uvicorn_calls
    assert app == "app.main:app" and kw["host"] == "127.0.0.1" and "ssl_certfile" not in kw


@pytest.mark.parametrize("name, value", [
    ("LAN_ADDRESS", ""), ("LAN_ADDRESS", "PC-A"), ("LAN_ADDRESS", "127.0.0.1"), ("LAN_ADDRESS", "8.8.8.8"),
    ("LAN_CLIENTS", "*"), ("LAN_CLIENTS", "0.0.0.0"), ("LAN_CLIENTS", "192.168.1.0/24"), ("LAN_CLIENTS", f"{B},x"),
])
def test_wrong_settings_do_not_start(lan_env, monkeypatch, uvicorn_calls, name, value):
    make_cert.main([])
    monkeypatch.setenv(name, value)
    assert serve.main() == 1 and uvicorn_calls == []


def test_no_certificate_does_not_start(lan_env, uvicorn_calls):
    assert serve.main() == 1 and uvicorn_calls == []


def test_lan_mode_is_always_https_with_login_limit(lan_env, monkeypatch, uvicorn_calls):
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("LOGIN_LIMIT", "off")
    make_cert.main([])
    assert serve.main() == 0
    [(app, kw)] = uvicorn_calls
    assert isinstance(app, serve.LanGuard)
    assert kw["ssl_certfile"] and kw["ssl_keyfile"] and kw["proxy_headers"] is False
    from app.config import cookie_secure, login_limit_enabled
    assert cookie_secure() and login_limit_enabled()


@pytest.fixture
def guarded(tmp_path):
    inner = FastAPI()
    inner.add_api_route("/availability", lambda: "slots")
    inner.add_api_route("/api/ping", lambda: "pong")
    app = serve.LanGuard(inner, serve.Lan(A, frozenset({B}), tmp_path, tmp_path))
    return lambda ip: TestClient(app, client=(ip, 50000))


def test_guard(guarded):
    assert guarded(B).get("/api/ping").json() == "pong"
    for path in ("/availability", "/docs", "/docs/", "/docs/oauth2-redirect", "/openapi.json", "/redoc"):
        assert guarded(B).get(path).status_code == 404
    for own in ("127.0.0.1", A):
        assert guarded(own).get("/availability").status_code == 200
    other = guarded("192.168.1.99")
    assert other.get("/api/ping").status_code == 403
    assert other.get("/api/ping", headers={"X-Forwarded-For": B}).status_code == 403


def test_certificate(lan_env, capsys):
    assert make_cert.main([]) == 0
    first = (lan_env / "key.pem").read_bytes()
    assert make_cert.main([]) == 1 and (lan_env / "key.pem").read_bytes() == first     # 不小心再跑一次不会换掉
    assert make_cert.main(["--replace"]) == 0 and (lan_env / "key.pem").read_bytes() != first
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(lan_env / "cert.pem", lan_env / "key.pem")
    from cryptography import x509
    cert = x509.load_der_x509_certificate((lan_env / "chatbot-a.cer").read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert [str(i) for i in san.get_values_for_type(x509.IPAddress)] == [A]
    assert cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is False
    assert cert.not_valid_after_utc.year >= datetime.now(timezone.utc).year + 4


def test_no_wa(session):
    staff = add_staff(session, "amy")
    assert add(session, "012-000 0001", staff) and add(session, "+60 12-000 0001", staff)
    assert not add(session, "hello", staff)
    assert opted_out_phones(session) == {"60120000001"}
