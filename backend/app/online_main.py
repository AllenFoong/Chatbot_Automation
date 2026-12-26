"""线上测试版的入口（Render，D87）：Admin Platform + Admin API + WhatsApp webhook 放在同一个程序、同一个网址。

免费的 Render 一个服务只有一个 port，所以把两个程序合起来。电脑 B 和开发电脑不用这个入口，照旧用 app.main、app.webhook_main。
这个网址是公开的：不用登录就看得到的 /availability、/docs 等在这里关掉。

启动：python -m app.online && uvicorn app.online_main:app
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request

from . import main, online, webhook, webhook_main

HIDDEN = ("/availability", "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if found := online.problems():
        raise RuntimeError("设定不对，没有启动：" + "；".join(found))
    # 挂在下面的程序，lifespan 不会自己跑：自动确认、早上接着回的背景在这里开
    async with main.lifespan(main.app), webhook_main.lifespan(webhook_main.app):
        yield


app = FastAPI(title="Online test", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.include_router(webhook.router)


@app.middleware("http")
async def keep_out_of_search_engines(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def hidden() -> None:
    raise HTTPException(status_code=404, detail="Not Found")


for _path in HIDDEN:
    app.add_api_route(_path, hidden, methods=["GET"])

app.mount("/", main.app)        # 放在最后：上面的先配对
