"""只有 WhatsApp webhook 的小程序（D35）。

开发时用 tunnel（例如 cloudflared）把它放到网上，让 Meta 把消息送进来。网上只看得到 /webhook：
看不到 Admin API、/availability（读 GPiS_Dev）和 /docs。AI_REPLIES_ENABLED 打开时，背景的 AI 回复会经
app/ai_tools.py 读 GPiS（空档、找病人），但网上还是只看得到 /webhook（D81）。

启动（在 backend/ 里）：uvicorn app.webhook_main:app --port 8001
"""

from __future__ import annotations

import logging
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import ai_agent, webhook
from .note_rules import get_note_rules

# 在视窗里看得到"收到几条消息"这类记录（只有数量和 ID，没有消息内容和电话号码，D38）
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")

_VERIFY_TOKEN = re.compile(r"(hub\.verify_token=)[^&\s]*")


class HideVerifyToken(logging.Filter):
    """uvicorn 的 access log 印出整个网址：Meta 确认 webhook 时，网址里有暗号（hub.verify_token），换成 ***。"""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(_VERIFY_TOKEN.sub(r"\1***", a) if isinstance(a, str) else a for a in record.args)
        return True


logging.getLogger("uvicorn.access").addFilter(HideVerifyToken())



@asynccontextmanager
async def lifespan(_: FastAPI):
    """开着的时候每 5 分钟看一次：昨晚 9PM 后来的消息，早上 9AM 起交回 AI 接着回（ai_agent.catch_up）。

    AI_CATCH_UP_LOOP=off 可以关掉（测试用）；AI_REPLIES_ENABLED 没打开时这个背景什么都不做。
    """
    get_note_rules()          # 设置文件有错、又没有上一份可以用：现在就停（D90）
    loop = None
    if os.environ.get("AI_CATCH_UP_LOOP", "on").strip().lower() != "off":
        loop = ai_agent.CatchUpLoop()
        loop.start()
    yield
    if loop is not None:
        loop.stop()


app = FastAPI(title="WhatsApp webhook", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.include_router(webhook.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
