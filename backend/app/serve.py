"""启动 Admin Platform（deploy/start-chatbot.ps1 用这个：python -m app.serve）。

- .env 没有 LAN_CLIENTS：和以前一样，http://127.0.0.1:8000，只有这台电脑自己打得开（D62）。
- .env 有 LAN_CLIENTS（电脑 A 当主机，D94）：诊所网络里写出来的电脑也打得开，网址是 https://<LAN_ADDRESS>:8000。
  网页里有病人的名字、号码，所以这时一定是：https、登录 cookie 只走 https、密码错太多次要等、
  只有名单里的 IP 进得来（防火墙之外再挡一次）、/docs 和 /availability（不用登录的）只有这台电脑自己打得开。
  证书先用 python -m app.make_cert 做。缺了什么就不启动，不会退回没有加密的连线。
"""

from __future__ import annotations

import ipaddress
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import uvicorn

from . import config  # noqa: F401  载入 backend/.env

PORT = 8000
# 不用登录就看得到的：员工用不到，不开放给其他电脑
LOCAL_ONLY_PATHS = ("/docs", "/redoc", "/openapi.json", "/availability")


@dataclass(frozen=True)
class Lan:
    address: str                 # 这台电脑（A）的 IP：网址、证书都用它
    clients: frozenset[str]      # 可以打开的其他电脑（B）的 IP
    cert: Path
    key: Path


def cert_dir() -> Path:
    """证书放在程序文件夹外面：更新程序时不用重做。"""
    configured = os.environ.get("LAN_CERT_DIR", "").strip()
    if configured:
        return Path(configured)
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Chatbot" / "cert"


def _ipv4(text: str, name: str) -> str:
    try:
        ip = ipaddress.IPv4Address(text)
    except ValueError as e:
        raise RuntimeError(f"{name}：{text!r} 不是 IP（例：192.168.1.20）") from e
    if not ip.is_private or ip.is_loopback or ip.is_unspecified:
        raise RuntimeError(f"{name}：{text} 不是诊所网络里的 IP（例：192.168.1.20）")
    return str(ip)


def lan_address() -> str:
    return _ipv4(os.environ.get("LAN_ADDRESS", "").strip(), "LAN_ADDRESS")


def lan_settings() -> Lan | None:
    """没有 LAN_CLIENTS = 不开放给其他电脑。写了但不完整：RuntimeError。"""
    raw = os.environ.get("LAN_CLIENTS", "").strip()
    if not raw:
        return None
    clients = frozenset(_ipv4(c.strip(), "LAN_CLIENTS") for c in raw.split(",") if c.strip())
    lan = Lan(lan_address(), clients, cert_dir() / "cert.pem", cert_dir() / "key.pem")
    if not (lan.cert.is_file() and lan.key.is_file()):
        raise RuntimeError(f"{cert_dir()} 里没有证书：先跑 python -m app.make_cert")
    return lan


class LanGuard:
    """只让这台电脑自己和名单里的 IP 进来。"""

    def __init__(self, app, lan: Lan):
        self.app, self.lan = app, lan

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        host = (scope.get("client") or ("", 0))[0]
        local = host == "127.0.0.1" or host == self.lan.address
        if scope["type"] != "http" or not (local or host in self.lan.clients):
            return await _refuse(scope, send, 403, b"This computer is not allowed.")
        path = scope["path"].rstrip("/")
        if not local and any(path == p or path.startswith(p + "/") for p in LOCAL_ONLY_PATHS):
            return await _refuse(scope, send, 404, b"Not Found")
        return await self.app(scope, receive, send)


async def _refuse(scope, send, status: int, text: bytes) -> None:
    if scope["type"] != "http":
        return await send({"type": "websocket.close", "code": 1008})
    await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"text/plain")]})
    await send({"type": "http.response.body", "body": text})


def main() -> int:
    try:
        lan = lan_settings()
    except RuntimeError as e:
        print(f"不启动：{e}", file=sys.stderr)
        return 1
    if lan is None:
        uvicorn.run("app.main:app", host="127.0.0.1", port=PORT, access_log=False)
        return 0

    # 开放给其他电脑时一定打开，不看 .env 怎么写
    os.environ["COOKIE_SECURE"] = "true"
    os.environ["LOGIN_LIMIT"] = "on"
    from .main import app

    # proxy_headers=False：不相信 X-Forwarded-For，IP 只看真正的连线
    uvicorn.run(LanGuard(app, lan), host="0.0.0.0", port=PORT, access_log=False, proxy_headers=False,
                ssl_certfile=str(lan.cert), ssl_keyfile=str(lan.key))
    return 0


if __name__ == "__main__":
    sys.exit(main())
