# 线上测试版（Render，D87，docs/online-test.md）：只有假资料。电脑 B、开发电脑不用这个档案。
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim
WORKDIR /srv/backend
COPY backend/requirements-lock.txt ./
RUN pip install --no-cache-dir -r requirements-lock.txt
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
COPY backend/clinic ./clinic
COPY --from=web /web/dist /srv/frontend/dist

# 不是秘密的设定写在这里；密码、token、API key 只填在 Render 的 Environment
ENV REMINDER_SOURCE=demo \
    COOKIE_SECURE=true \
    LOGIN_LIMIT=on \
    AI_REPLIES_ENABLED=true \
    TZ=Asia/Kuala_Lumpur \
    PYTHONUNBUFFERED=1 \
    PORT=10000

RUN useradd --no-create-home --shell /usr/sbin/nologin chatbot
USER chatbot
CMD ["sh", "-c", "python -m app.online && exec uvicorn app.online_main:app --host 0.0.0.0 --port \"$PORT\""]
