# 线上测试版（Render + Neon，D87）

不用开私人电脑：用手机传 WhatsApp 就能测 AI，用任何浏览器都能看 Admin Platform。**全部步骤用浏览器完成，不用装东西、不用打指令。**

- **Render** = 跑程序的电脑（网页 + AI + 收 WhatsApp）。
- **Neon** = 放资料的地方（PostgreSQL）。
- 只有**假资料**：不连 GPiS，也不影响诊所的电脑 A、B。
- 每次有修改合并进 `main`，Render 会自己更新。

## 先记住

1. 密码、token、API key **只填在 Render 的画面**。不要贴到对话、截图、GitHub。
2. WhatsApp 只用 **Meta 测试号码 + 自己的手机**。跟 AI 说话时用假名字，不要打真的病人资料、IC 号码。
3. 用公司电脑：开 InPrivate / 无痕视窗，不要让浏览器记住密码，做完登出。
4. 看到要付费或要填信用卡的画面：**先停下来**，截图（遮住密码）回来问。

## 第 1 部分：先让网页出现（大约 20 分钟）

### 1. 合并 PR

在 GitHub 打开这次的 PR → *Merge pull request*。

### 2. Neon（放资料）

1. 打开 <https://neon.com> → *Sign up*（可以用 GitHub 登入）。
2. *Create project*：
   - 名字：`chatbot-test`
   - Region：**AWS Asia Pacific (Singapore)**
   - 其他不用改。
3. 按 *Connect*，会看到一串 `postgresql://…` 开头的网址 → 复制。里面有密码，下一步直接贴进 Render。

### 3. Render（跑程序）

1. 打开 <https://dashboard.render.com> → 用 **GitHub** 登入。
2. *New* → **Web Service**（不要选 *Blueprint*、*Postgres*）。
3. 来源选 *Git Provider* → 连接 GitHub，只给 `Chatbot_Automation` 这一个仓库的权限 → 选它。
4. 照这样填：

   | 栏位 | 填什么 |
   |---|---|
   | Name | 自己取，例 `chatbot-test-` 加几个乱数字。网址会是 `https://<这个名字>.onrender.com` |
   | Language | **Docker** |
   | Branch | `main` |
   | Region | **Singapore** |
   | Plan / Instance Type | **Free** |

5. 环境变量（*Environment Variables*，可能在 *Advanced* 里）加两个：

   | Key | Value |
   |---|---|
   | `DATABASE_URL` | 第 2 步复制的那一串，直接贴上 |
   | `ONLINE_ADMIN_PASSWORD` | 自己想一个**至少 12 个字**的新密码（不要用别处的密码） |

6. 按 *Deploy web service*，等几分钟。日志（*Logs*）出现 `线上测试版准备好了` 就成功。

### 4. 看网页

打开 `https://<你的名字>.onrender.com` → 用户名 `admin`、密码是刚才的 `ONLINE_ADMIN_PASSWORD`。
*Conversations* 有 3 段假的对话，*Requests* 有 3 个假的请求，就是对了。

## 第 2 部分：接上 WhatsApp 和 AI（大约 20 分钟）

### 5. 在 Render 加 6 个设定

Render → 你的 service → *Environment*，加上这些，再存起来（Render 会重新部署）：

| Key | 从哪里拿 |
|---|---|
| `WHATSAPP_VERIFY_TOKEN` | 自己想一串英文字母和数字，第 6 步要填一样的 |
| `WHATSAPP_APP_SECRET` | [Meta App](https://developers.facebook.com/apps/) → 测试 App → *App settings* → *Basic* → *App secret* → *Show* |
| `WHATSAPP_PHONE_NUMBER_ID` | 测试 App → *WhatsApp* → *API Setup* → *Phone number ID*（是 ID，不是电话号码） |
| `WHATSAPP_ACCESS_TOKEN` | System User 的 token（60 天）：做法在 [`backend/README.md`](../backend/README.md)「Phase 5a」第 4b 步。只按 *Generate token*，**不要按 *Revoke tokens***（私人电脑用的旧 token 会失效） |
| `WHATSAPP_ALLOWED_RECIPIENTS` | 自己的手机号码，例 `60123456789`。多个人用逗号分开；每个号码也要在 Meta 的 *Manage phone number list* 里 |
| `ANTHROPIC_API_KEY` | [Claude Console](https://platform.claude.com/) → *API keys* → 建一个新的，名字例 `online-test` |

AI 是唯一照用量收费的：默认的 Opus 一段对话大约 US$0.2。想省钱，多加一个 `AI_MODEL` = `claude-haiku-5-5`（大约 US$0.01，但回答品质不同）。
在 Claude Console 只储一点点额度、不要开自动加值，就不会超支。

### 6. 告诉 Meta 新的网址（只做一次）

测试 App → *WhatsApp* → *Configuration* → *Edit*：

- *Callback URL*：`https://<你的名字>.onrender.com/webhook`（最后一定要有 `/webhook`）
- *Verify token*：和 `WHATSAPP_VERIFY_TOKEN` 一样
- 先打开一次网站（叫醒它），看到登入画面后再按 *Verify and save*
- *Webhook fields* 的 `messages` 要是打开的

之后网址不会变，不用像 cloudflared 那样每次改。改了以后消息送去线上版，私人电脑收不到；要换回去就把 *Callback URL* 改回来。

### 7. 测试

1. 先打开网站，等登入画面出现。
2. 在 **早上 9 点到晚上 9 点**，用手机传 `你好` 给 Meta 测试号码 → 应该收到选单。
3. 传 `我想约洗牙，下星期五早上` → AI 给时间 → 选一个 → *Requests* 的 *Pending* 有新的一张。
4. 继续照 [`backend/README.md`](../backend/README.md)「6b 完成的条件」的第 4b–9 项测（那里的「视窗」不用管）。

## 免费版要知道的事

| 情况 | 会怎样 |
|---|---|
| 15 分钟没人用 | Render 会休眠。下一次打开要等 1–2 分钟。**测试前先打开一次网站**就不会等 |
| 休眠时手机传了消息 | Meta 送不到会再试（最多 7 天），所以会晚一点才回；同一条送两次也只会处理一次 |
| 晚上 9 点后传的消息 | 转给员工；隔天 9 点后**要有人打开网站叫醒它**，AI 才会接着回（开着 5 分钟内） |
| Render 一个月 750 小时 | 一个网站就算整个月不休眠也够 |
| Neon 1 GB、每月 100 CU-hours | 测试很够；用完了要等下个月 |
| 预约资料 | 每一天都是同样的假预约。按 *Confirmed* 之后，那个时间不会变成「有人」（没有真的 GPiS 可以输入） |
| WhatsApp token | 60 天失效，照第 5 步换新的 |

这些限制测试没问题，**正式给病人用不可以用这个版本**：会休眠，也还没解决怎么安全读诊所的 GPiS。

## 有问题时

| 看到什么 | 怎么办 |
|---|---|
| 日志 `设定不对，没有启动` | 下面几行写了哪一个要改。到 *Environment* 改好再存 |
| 日志有 `password authentication failed` 或连不上数据库 | `DATABASE_URL` 没复制完整：回 Neon 按 *Connect* 再复制一次 |
| 登入时 `Too many wrong logins` | 错了太多次，等画面写的分钟数 |
| 忘记密码 | 加 `ONLINE_ADMIN_USERNAME` = 一个新名字（例 `allen2`）、`ONLINE_ADMIN_PASSWORD` = 新密码，存起来 → 会多一个新的管理员 |
| Meta 说 *couldn't be validated* | 网站还在休眠（先打开它再按一次）；网址少了 `/webhook`；或 verify token 不一样 |
| 手机传了，*Conversations* 没有 | 看日志：`401` = `WHATSAPP_APP_SECRET` 不对；`号码 ID` = `WHATSAPP_PHONE_NUMBER_ID` 不对；什么都没有 = Meta 没送来，检查第 6 步 |
| *Conversations* 有，但变成 *Needs staff* | 打开对话看原因。`outside AI hours` = 不在 9AM–9PM；其他多半是 `ANTHROPIC_API_KEY` 不对或没额度。改好后按 **Hand back to AI** |

日志没有消息内容、电话号码、密码，可以复制回来问；*Environment* 页面不要截图。

不想用了：Render 的 service → *Settings* → *Delete*；Neon 的 project → *Settings* → *Delete*；Claude Console 删掉那个 API key。

## 程序怎么改的（给开发者）

- `Dockerfile`：build 网页 + Python，启动时先 `python -m app.online`（检查设定 → 改表 → 诊所设置 → 第一个管理员 → 假对话），再开 `app.online_main`。
- `app/online_main.py`：把 Admin Platform 和 webhook 合成一个程序（免费的 Render 只有一个 port）；不用登入的 `/availability`、`/docs` 关掉。
- 不是 `REMINDER_SOURCE=demo`、填了 `GPIS_CONNECTION_STRING`、允许名单是 `*`、没开 https cookie 或登入限制 → **拒绝启动**。
- 登入限制（`app/login_limit.py`）：15 分钟内同一个用户名错 5 次、整个网站错 30 次就要等。只有 `LOGIN_LIMIT=on` 才有作用。
- 电脑 B 不用这个入口，也没有这些设定：行为不变，不用更新。没有改表。
- 不用 `render.yaml`（Blueprint）：手动建 *Web Service* 只要填两个值，也比较不会被要求填信用卡。

资料来源（2026-12-24）：[Render 免费方案](https://render.com/docs/free)、[Render Web Service](https://render.com/docs/web-services)、[Neon 价钱](https://neon.com/pricing)、[Neon 的 pooling 不支持 advisory lock](https://neon.com/docs/connect/connection-pooling)、[Meta webhook 重送](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview)。

### 云端容器的测试记录（2026-12-24，全部假资料）

- `pytest` 600 passed（PostgreSQL 16，新增 24 个），用 `requirements-lock.txt` 的版本。
- 用这个 `Dockerfile` 做的 image，限制 0.1 CPU、512 MB（Render 免费版的大小）：启动 33 秒，再启动 35 秒，刚启动时大约 70 MB；用浏览器登入、看过 4 个页面；签名正确的假 webhook 存进去；没有 API key 时转员工；再启动没有重复放假资料。
- 还没试过的：真的 Render、Neon、Meta、Claude API。
