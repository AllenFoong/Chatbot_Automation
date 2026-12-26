# Frontend（Phase 4b：Admin Platform 网页）

员工用的网页：看 WhatsApp 对话、接手 / 交回 AI、确认预约请求、预约提醒的名单（Phase 5b）、改诊所设置、管理员工账号。
**画面是英文**（D24），资料全部来自 Phase 4a 的 `/api`（说明见 [`backend/README.md`](../backend/README.md)「Admin Platform 的 API」）。

React 19 + TypeScript + Vite。只多用了一个套件 React Router（网址 ↔ 画面）；没有 UI 套件（D30）。

## 文件

| 文件 | 内容 |
|---|---|
| `src/api.ts` | 调用后端 `/api` 的地方都在这里；错误变成一句英文；401 → 回登录画面 |
| `src/types.ts` | API 回传的资料长什么样子（= 后端的 Pydantic model） |
| `src/auth.tsx` | 谁登录了（问 `/api/auth/me`）；登录、登出 |
| `src/App.tsx` | 外框：左边的选单、各个页面的网址；登录后先到 Reminders（D66） |
| `src/components.tsx` | 共用的小元件（底下是 shadcn/ui，D83）：每页的外框（`Page`）、标题（`PageHeader`）、提醒框（`Notice`）、分页按钮（`Tabs`）、错误、读取中、没有资料、表单的一栏（`Field`）、密码栏、开关、弹出视窗（`Modal`） |
| `src/icons.tsx` | 自己画的几个图示（牙齿、WhatsApp …）；其他图示用 `lucide-react`（D83） |
| `src/index.css` | 全部的样式设定（D83）：Tailwind CSS 4；颜色、圆角放在 `:root` 的变数（天蓝色，D88），shadcn 的颜色名字对应到这些变数。页面直接写 Tailwind 的 class（以前的 `styles.css` 删掉了） |
| `src/components/ui/` | shadcn/ui 的元件（D83）：Button、Card、Badge、Alert、Tabs、Dialog、Table、Input、Textarea、NativeSelect、Checkbox、Switch、Label、Progress、Collapsible、Separator、Avatar |
| `src/components/vendor/` | React Bits 的 3 个元件的原码（D88）：Scanner、SpotlightCard、Counter；授权文字 `LICENSE-react-bits.md` 要留着 |
| `src/lib/utils.ts` | shadcn/ui 的 `cn()`（合并 class） |
| `components.json` | shadcn/ui 的设定：开发电脑可以用 `npx shadcn@latest add <元件>` 加新的元件 |
| `src/hooks.ts` | `useLoad`（读资料、自动更新）、`useAction`（按钮做事情） |
| `src/format.ts` | 日期时间的显示（一律马来西亚时间） |
| `src/schedule.ts` | 排班送出前的检查（和数据库的 CHECK 一样，信息比较好懂） |
| `src/pages/` | 各个画面：登录、对话、预约请求、预约提醒、设置（`settings/`）、员工账号、我的账号 |
| `src/**/*.test.ts(x)` | 测试（Vitest），全部用假资料、假后端 |
| `vite.config.ts` | 开发用的网页服务器：`/api` 转给 FastAPI |
| `package.json`、`package-lock.json` | 套件和固定的版本（`npm ci` 照 lock 文件装，每台电脑装到的一模一样） |

## 画面

左边是选单（*Daily work*：Reminders、Conversations、Requests；*Clinic setup*：Settings、Staff accounts），下面是自己的名字（*My account*）和 *Log out*。
**登录后先到 `/reminders`**（D66）。每页上面是标题、一句说明和那一页的按钮；浏览器分页显示「页名 · Clinic Admin」。
☰（hamburger）：电脑萤幕在选单左上角，按了选单收成只有图示（内容比较宽），再按一次展开，这台电脑的浏览器会记住；窄的萤幕（平板、手机）在上面一排，按了选单从左边滑出来，按旁边、按 `Esc`、选了页面就关。

| 网址 | 谁能用 | 做什么 |
|---|---|---|
| `/conversations` | 所有员工 | 对话列表（Open / Needs staff / AI replying / Closed），每 15 秒更新 |
| `/conversations/12` | 所有员工 | 完整对话；**Take over**（AI 停止回复）、**Hand back to AI**、**Close**、经 WhatsApp 回复（Phase 5a） |
| `/requests` | 所有员工 | 预约请求；**Confirm**（先在 GPiS 录入，可以填 GPiS AppointmentID）、**Reject**、**Patient cancelled** |
| `/reminders` | 所有员工 | 预约提醒的名单（Phase 5b）：*Ready* / *Needs staff* / *Not appointments*（分页名字后面是数目）；每个号码一张卡片，一排 3 张（视窗窄的时候 2 张、手机 1 张）：上面名字、号码和状态（*To send* / *Opened* / *Not sent*），中间时间和医生，下面按钮，最下面 *Message* 和 *NO WA*；上面有「Opened in WhatsApp: x of y」；**Open in WhatsApp**（消息已经填好，员工按 Enter，D54；按过会记下来，别的员工也看得到，D58）；*Mark as not sent*；*Copy message*；**NO WA**（这个号码不要提醒，D55）。每次 *Refresh* 都重新读 GPiS |
| `/settings/...` | 看：所有员工；改：**ADMIN** | 医生和排班、疗程、假期（一键导入公共假期）、医生请假、每格上限 |
| `/staff` | **ADMIN** | 员工账号：新增、改权限、停用、重设密码 |
| `/account` | 所有员工 | 改自己的密码 |

- 选单上的红色数字：要员工处理的对话（`HUMAN`）、待确认的请求（`PENDING`），每 30 秒更新。
- 回复病人（Phase 5a）：对话下面的 *Reply on WhatsApp*，`Ctrl + Enter` 也能送出。病人最后一条消息 24 小时之后不能回（WhatsApp 的规定），画面会说明。
  发出的消息下面显示送到哪一步：*Sending…* / *Sent* / *Delivered* / *Read* / *Not delivered*（红字是原因）。设定 WhatsApp 的步骤见 [`backend/README.md`](../backend/README.md)「Phase 5a」。
- STAFF 看不到修改的按钮，但**真正挡住的是后端**（STAFF 直接呼叫 API 会得到 403）。

## 在开发电脑上安装（Windows，只做一次）

需要 **Node.js 22.13 或以上**（`node --version` 确认）。在仓库的 `frontend` 文件夹里：

```powershell
cd <仓库位置>\frontend
npm ci
```

`npm ci` 会照 `package-lock.json` 装套件到 `frontend\node_modules\`（不进仓库）。最后应该显示 `found 0 vulnerabilities`。
PowerShell 说不能执行 `npm.ps1` 的话，跟 Phase 2 一样先跑 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`。

## 使用

要开**两个** PowerShell 视窗：

```powershell
# 视窗 1：后端（和 Phase 4a 一样）
cd <仓库位置>\backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload

# 视窗 2：网页
cd <仓库位置>\frontend
npm run dev
```

浏览器打开 <http://localhost:5173>，用 Phase 4a 建的账号登录。

- 网页在 `localhost:5173`，后端在 `127.0.0.1:8000`。浏览器只跟 5173 说话，`/api/...` 由 Vite 转给后端（`vite.config.ts` 的 `proxy`）。
  这样浏览器看到的是同一个网址，`SameSite=Strict` 的登录 cookie 才会被带上，后端也不用开 CORS（D29）。
- 只在自己电脑上用：**不要**加 `--host`（`vite.config.ts` 固定只听 `localhost`）。
- 改了 `src/` 里的文件，浏览器会自动更新，不用重开。
- 画面显示 *The server is not responding. Is the backend (uvicorn) running?*：视窗 1 没开或出错了。
- 想要重新开始（假资料改乱了）：见下面「重设假资料」。

## 测试

```powershell
npm test            # Vitest：47 个测试，假后端、假资料，不需要开 uvicorn
npm run build       # TypeScript 检查 + 打包到 dist\（不进仓库）
```

`npm run build` 先跑 `tsc`：栏位名字打错、少处理 `null` 时会在这里失败。

## Phase 4b 完成的条件（在开发电脑上测试）

1. `node --version` → v22.13 或以上；`npm ci` → `found 0 vulnerabilities`。
2. `npm test` → **31 passed**；`npm run build` → `✓ built`，没有错误。
3. 后端 `pytest` 还是 **131 passed**（4b 在后端只改了 `seed.py` 的疗程代码）。
4. 补上新的疗程代码（2026-10-06，W28–W30）：在 `backend` 跑 `python -m app.db.seed` → `services: 新增 2 行`（`ISSUE CROWN`、`ISSUE BRIDGE`）。
   `SC`、`SCAN B` 已经在数据库里，`seed` 不会改它们，所以在清单第 7 项用网页改。
5. 开两个视窗，照下面的清单在浏览器上点一次（`chatbot_dev` 的假资料，先跑过 `python -m app.db.demo`）：

| # | 做什么 | 应该看到 |
|---|---|---|
| 1 | 打开 <http://localhost:5173/requests>，密码故意打错 | 红字 *Wrong username or password*，密码栏清空 |
| 2 | 用 ADMIN 账号登录 | 直接到 *Appointment requests*；Demo Kid A、Demo Kid B 互相显示 *Together with* |
| 3 | Demo Kid A → **Confirm** → 填 `123456` → *Entered in GPiS – confirm* | 从 Pending 消失；*Confirmed* 分页看得到 `GPiS AppointmentID 123456` |
| 4 | *Conversations* → Demo Mum → **Take over** | 黄色横条 *Staff is handling this conversation (你的名字)*；选单 Conversations 的数字 +1 |
| 5 | **Hand back to AI** | 回到 *The AI is replying …* |
| 6 | *Settings → Doctors & schedules*：星期六 *Last slot* 选比 *Start* 早的时间 | 红字说明哪里错，*Save schedule* 不能按；改回来 → *Saved.* |
| 7 | *Treatments* → `C/UP` → Edit → 改名字 → Save；`SC` → Edit → *Group* 选 `CROWN` → Save；`SCAN B` → *Group* 选 `BRIDGE` | 名字更新（代码里有 `/` 也没问题）；`SC`、`ISSUE CROWN` 都是 `CROWN`，`SCAN B`、`ISSUE BRIDGE` 都是 `BRIDGE` |
| 8 | *Clinic closures* → **Import public holidays for 2026** | *Added 11 day(s)*（诊所休的那几种，D61；已经导入过的话：*Added 0 day(s); 11 were already there*） |
| 9 | 加一个已经有的日子（例 2026-02-17） | *This date is already a closure day.* |
| 10 | *Staff accounts* → 加一个 STAFF 账号 → 登出 → 用它登录 | 看不到 *Staff accounts*；*Settings* 显示 *Only an admin can change them*，没有 Edit 按钮 |
| 11 | 用另一个浏览器（或无痕视窗）以 ADMIN 登录，停用那个 STAFF；回到 STAFF 的视窗点 *Requests* | 马上回到登录画面 |
| 12 | 把浏览器视窗拉窄（像手机） | 选单换行，对话列表 / 对话内容分开显示，不会挤在一起 |

测完把结果记在下面「测试记录」，再开 PR。截图如果用的是 `chatbot_dev` 的假资料，可以直接贴回来。

### 重设假资料

`chatbot_dev` 的假资料被改乱了，想从头再测一次：在 SQL Shell (psql) 用 `postgres` 登录，

```sql
DROP DATABASE chatbot_dev WITH (FORCE);
CREATE DATABASE chatbot_dev OWNER chatbot;
```

再到 `backend` 跑 `alembic upgrade head` → `python -m app.db.seed` → `python -m app.db.create_staff …` → `python -m app.db.demo`。
**只对 `chatbot_dev` 做**，它里面只有假资料。

## 画面整理（D66）：在开发电脑上测试

1. `npm ci` → `found 0 vulnerabilities`；`npm test` → **47 passed**；`npm run build` → `✓ built`，没有错误。
2. 后端 `pytest` 还是全部通过（这一次没有改后端）。
3. `backend\.env` 暂时加 `REMINDER_SOURCE=demo`、`WHATSAPP_ALLOWED_RECIPIENTS=<自己的号码>`（只有第一组会是自己的号码，D54），开两个视窗，照下面的清单点一次。测完把 `.env` 改回来。

| # | 做什么 | 应该看到 |
|---|---|---|
| 1 | 打开 <http://localhost:5173>，密码故意打错 | 中间一张登录卡片（牙齿图示、*Clinic Admin*）；红框 *Wrong username or password*，密码栏清空 |
| 2 | 用 ADMIN 账号登录 | **直接到 Reminders**；左边选单 *Reminders* 是绿色底；浏览器分页名字 *Reminders · Clinic Admin* |
| 3 | 看 *Ready* | 一个号码一张卡片、一排 3 张；卡片右上角 *To send*；同一排的卡片一样高、按钮对齐；*NO WA: stop reminders* 在右下角（红字）；分页 *Ready* 后面有数目 |
| 4 | 自己号码那张卡片按 **Open in WhatsApp** → WhatsApp Desktop 打开（**不要按 Enter**）→ 回到网页 | 那张卡片变成 *Opened*、绿色框；上面「Opened in WhatsApp: 1 of …」和绿色进度条马上变；按钮下面写谁、几点按的 |
| 5 | 那张卡片按 *Mark as not sent* | 变成 *Not sent*，按钮变回 *Open in WhatsApp*；进度条退回去 |
| 6 | *Message* | 打开填好的消息（和 WhatsApp 里的一样）；同一排其他卡片不会跟着拉长 |
| 7 | *Needs staff* 分页 | 也是一排 3 张卡片，时间下面是黄色的原因（例 *Lab work not marked as arrived (\*C)*）；没有 *Open in WhatsApp* |
| 8 | *Not appointments* 分页 | 一张小表：原因和数目 |
| 9 | 选别的日期 → *Show* → *Back to today's reminders* | 换日期、再回来；上面的说明写读的是哪一天、几点读的 |
| 10 | *Settings* 的 5 个分页、*Staff accounts*、*My account* | 表格有灰色表头、按钮在右边；新增的表单在下面的白色卡片里；*Deactivate*、*Delete* 是红字 |
| 11 | *Conversations*、*Requests* | 没有资料时中间显示图示和一句话（*No conversations.* 等） |
| 12 | 浏览器视窗拉到 1366 宽、再拉窄（像手机） | 1366：左边选单、卡片一排 3 张、内容不用左右捲；再窄一点一排 2 张；很窄（像手机）：上面一排 ☰，卡片一排 1 张 |
| 13 | 用 STAFF 账号登录 | 选单没有 *Staff accounts*；*Settings* 上面蓝色框 *Only an admin can change them*，没有 Edit 按钮 |
| 14 | 电脑萤幕：选单左上角的 ☰ | 选单收成只有图示（红色数字还在图示右上角），卡片变宽；滑过图示显示名字；按 `F5` 重新整理还是收起的；再按 ☰ 展开 |
| 15 | 视窗拉窄（像手机）：上面一排的 ☰ | 选单从左边滑出来、后面变灰；按灰色的地方、按 `Esc` 都会关；选一个页面会到那一页、选单自己关 |

测完把结果记在下面「测试记录」。B 要等开发电脑测过，再照 [`docs/deploy-pc-b.md`](../docs/deploy-pc-b.md) 第 9 节更新。

## 员工账号：看密码的眼睛、删除账号（D75）：在开发电脑上测试

- 所有密码栏（登入、*My account* 改密码、*Staff accounts* 新增 / 重设）右边有**眼睛**：按一下看得到打的字，再按一下藏起来。只在这台电脑的画面上，不会送出去。
- *Staff accounts* 每一行（自己那一行除外）多了 **Delete**：只删得掉**没在系统里做过事**的账号（建错、重复的）。
  做过事的（回过消息、负责过对话、确认过请求、通知过病人、按过提醒、标记过 NO WA）会在那一行下面写原因，请改用 **Deactivate**：
  删了的话，旧的记录就不知道是谁做的。自己的账号、最后一个 ADMIN 不能删。
- 后端：`DELETE /api/staff/{id}`（只有 ADMIN），删掉时那个人登录中的 session 一起删。

| # | 做什么 | 应该看到 |
|---|---|---|
| 1 | `pytest` 429 passed；`npm test` 60 passed；`npm run build` 成功 | — |
| 2 | 登入画面打密码 → 按密码栏右边的眼睛 → 再按一次 | 看得到打的字 → 又变回圆点 |
| 3 | ADMIN → *Staff accounts* → 新增 `typo`（随便的名字、密码，按眼睛看一下）→ **Add account** | 表格多了 `typo`；下面的密码栏清空、回到隐藏 |
| 4 | `typo` 那一行 → **Delete** → OK | `typo` 不见了 |
| 5 | 做过事的账号（例 Phase 4b 测试用过的 STAFF）→ **Delete** → OK | 那一行下面红字 *… has … Deactivate the account instead …*，账号还在 |
| 6 | 自己那一行 | 没有 *Delete* |
| 7 | 用 STAFF 登入 → *My account* → 三个密码栏都有眼睛 | 按了看得到、再按藏起来 |

云端（2026-10-18，只用假资料）：`pytest` 429 passed（新增 2 个：没用过的删得掉、STAFF 不能删、删了以后它的 session 不能用；
用过的、自己的删不掉）；`npm test` 60 passed（眼睛、删除 / 删不掉的原因在那一行下面、自己那一行没有 Delete）；
headless Chromium 点过：登入的密码栏按眼睛看得到；新增再删掉 `typo`；做过事的 `amy` 删不掉、原因整排显示。
找到、已经改好：眼睛按钮放在 `<label>` 里，密码栏的名字变成「Password Show password」（读屏软件会念错）→ 按钮放到 label 外面。

## *To tell patient* 的弹出视窗（D73 ③）：在开发电脑上测试

- *To tell patient* 的卡片和别的分页一样，只放主要资料（疗程、医生、*In GPiS* 的日期 / 时间 / 医生）；下面只有 **Tell the patient** 和 *Patient cancelled*。
- 按 **Tell the patient** → 画面中间弹出视窗（和 *Entered in GPiS ✓* 同一种）：标题有病人名字，下面一行是 GPiS 的日期、时间、医生、号码；
  里面是黄色的原因（*Not sent by the system: …*）和消息；下面是 *Back*、*Copy message*、*Open in WhatsApp*（号码在允许名单才有）、**Patient told ✓**。
- *Back*、右上角 ×、Esc、点视窗外面都是关掉，什么都不改。窄的萤幕按钮会换行。

用 6a-2c 第 6 项第一次跑留下的 Demo Auto（AppointmentID `990001006`，当时号码不在允许名单）测，或任何一个在 *To tell patient* 的请求：

| # | 做什么 | 应该看到 |
|---|---|---|
| 1 | `git pull` → `npm test` 60 passed；`npm run build` 成功 | — |
| 2 | *Requests* → *To tell patient* | 卡片里**没有**黄色原因、消息、*Patient told ✓*；有 **Tell the patient** |
| 3 | **Tell the patient** → Esc；再按一次 → 点视窗外面 | 视窗打开、关掉，请求还在 *To tell patient* |
| 4 | 再按 **Tell the patient** | 黄色 *Not sent by the system: This number is not in WHATSAPP_ALLOWED_RECIPIENTS (development). …*、消息 `好的哟，已经帮你预约了哦😊 …`、*Copy message*；号码现在在允许名单的话也有 *Open in WhatsApp* |
| 5 | **Patient told ✓** | 视窗关掉；*Every confirmed patient has been told.*；*Confirmed* 分页的卡片有 *Patient told … (by staff)* |

云端（2026-10-18，只用假资料）：`npm test` 60 passed（卡片里没有原因和按钮；视窗里有原因、*Open in WhatsApp* 的链接、*Patient told ✓*；
*Back* 关掉不送任何请求）；`npm run build` 成功；headless Chromium 1366 / 400 宽截图、Esc 和点视窗外面都关得掉；
*Entered in GPiS ✓* 的视窗改成共用同一个 `Modal` 之后照旧。找到、已经改好：400 宽时视窗下面 3 个按钮挤出视窗 → 按钮会换行。

## 全部换成 shadcn/ui（D83）：在开发电脑上测试

**每一页都换了**（登录、选单、Reminders、Conversations、Requests、Settings 5 块、Staff accounts、My account），原来的 `styles.css` 删掉了。
功能、按钮的名字、网址都没有变，只有样子变。有新套件，`git pull` 之后要先 `npm ci`。

```powershell
cd frontend
git pull
npm ci                        # 装新套件（Tailwind、Radix、lucide-react …）
npm test                      # 应该 66 passed
npm run build                 # ✓ built
npm run dev                   # 视窗 1 的 Admin API 也要开着；backend\.env 加 REMINDER_SOURCE=demo
```

另一个视窗放一点假资料（对话、请求）：`python -m app.db.demo`。打开 `http://localhost:5173`：

| # | 做什么 | 应该看到 |
|---|---|---|
| 1 | 上面的指令 | `npm test` 66 passed；`npm run build` 成功 |
| 2 | 登录画面 | 中间一张白色卡片：牙齿图示、*Username*、*Password*（右边眼睛）、天蓝色 **Log in**；打错密码有红色框 |
| 3 | 左边选单 | 白色一栏（页面往下拉也一直白到底）；选到的那页浅蓝底；Conversations、Requests 后面红色数字；☰ 收成只有图示、再按展开 |
| 4 | *Reminders* → 卡片下面的 **Message** | 画面中间弹出视窗：标题 *Message – 名字*、整条消息、*Copy message*、**Done**；Esc、×、点外面都关掉；卡片本身不变高 |
| 5 | *Conversations* | 左边列表（选到的浅蓝底）、右边对话：病人的消息靠左灰色、AI 靠右浅青、员工靠右浅蓝紫；下面 *Reply on WhatsApp*、**Send** |
| 6 | *Requests* | 每个请求一张卡片：资料在浅灰框里；**Entered in GPiS ✓**、*Reject*、*Patient cancelled*；按 **Entered in GPiS ✓** → 弹出视窗、GPiS 的预约一行一个框，选到的变青绿框 |
| 7 | *Settings* 5 块 | 上面一排灰底的切换（选到的白色）；表格有灰色表头；*Slots & auto-confirm* 的开关是天蓝 / 灰色；*Save* 之后绿色 *Saved.* |
| 8 | *Settings → Doctors & schedules* → **Schedule** → 改一天 → **Save schedule** | 排班表每天一行、时间是下拉选单；排错有红色框写原因 |
| 9 | *Staff accounts*（ADMIN） | 表格；*Make staff* / *Reset password* 是白色按钮，*Deactivate* / *Delete* 是红字；下面 *Add a staff account* |
| 10 | *My account* | 名字卡片 + *Change password*（三个密码栏都有眼睛） |
| 11 | 视窗缩窄（或手机宽度） | 上面一排 ☰ 打开选单；卡片一排一张；表格在卡片里左右拉；没有整页左右卷动 |
| 12 | 用 STAFF 帐号 | *Settings* 看得到、不能改（开关灰色拨不动）；选单没有 *Staff accounts* |
| 13 | *Reminders*（Ready、Needs staff）、*Requests* 一排几张卡片 | 名字、预约的框、按钮、最下面一行在每一排都对齐（一样高）；*Message* 是弹出视窗，卡片不会变高 |

不喜欢的地方（颜色、大小、排法）直接说：颜色在 `src/index.css` 最上面，元件在 `src/components/ui/`。

## 上线

`npm run build` 产生的 `dist\` 是普通的 HTML / JS / CSS 文件，要和 `/api` 放在**同一个网址**下，cookie 才会带上。

- **5b 试跑（电脑 B）**：FastAPI 同时提供 `dist\`，只听 `127.0.0.1`，用 `http://localhost:8000`（D62，步骤见 [`docs/deploy-pc-b.md`](../docs/deploy-pc-b.md)）。
- **以后放到网络上（Phase 7）**：要用 https 并把 `COOKIE_SECURE=true`。

开发时照旧用 `npm run dev`。

## 测试记录

云端容器（2026-10-06，Node 22.22 和 **22.13.0** 各跑一次，PostgreSQL 16，只用假资料）：

- `npm ci` → 133 个套件，`found 0 vulnerabilities`；每个套件的 `engines` 都接受 Node 22.13。
- `npm test` → 31 passed；`npm run build` → 成功（JS 约 93 kB gzip）。
- 后端 `pytest` → 131 passed（后端只改了 `seed.py` 的疗程代码）。
- 补上 `ISSUE CROWN`、`ISSUE BRIDGE` 后：模拟旧的 `chatbot_dev`（24 个疗程）再跑 `seed` → `services: 新增 2 行`；在网页把 `SC`、`SCAN B` 的 *Group* 改成 `CROWN`、`BRIDGE`，重新整理后还在。
- 用 headless Chromium 连 `npm run dev` + `uvicorn` + `chatbot_dev`（seed + demo 假资料）点过上面清单 1–12，全部正常，浏览器 console 没有 React 警告。

开发电脑（2026-10-06，Windows、Node.js v22.13.0、PostgreSQL 18，`chatbot_dev` 的假资料）：

- 「Phase 4b 完成的条件」1–5 全部通过：`npm ci`、`npm test`、`npm run build`、后端 `pytest`、`seed` 补上 2 个疗程代码。
- 测试清单 1–12 项全部正常（包括 `SC`、`SCAN B` 的 *Group* 改成 `CROWN`、`BRIDGE`）。

结论：Phase 4b 完成。

### 画面整理（D66，2026-10-13，云端容器）

- PostgreSQL 16、Python 3.11、Node 22.22，只用假资料（`REMINDER_SOURCE=demo`、假的员工帐号和对话）。
- `npm test` → 44 passed（*Ready* 等分页的名字改成「Ready 1」，加了「按了 Open in WhatsApp 之后进度马上更新」的检查）；加了 ☰ 之后 47 passed（收起 / 展开、记住；窄萤幕打开、选了页面就关、`Esc` 关）；`npm run typecheck`、`npm run build` 成功。
- 后端 `pytest` → 303 passed（后端没有改）。
- 提醒名单先做成一个号码一行，看过截图后改成卡片、一排 3 张（1024 宽 2 张、400 宽 1 张）；打开一张卡片的 *Message*，同一排其他卡片不跟着拉长。
- ☰：1366 宽收起后选单 72px、只有图示，重新整理还是收起；400 宽按 ☰ 选单滑出来，选了 *Settings* 就关；1366、1024、400 宽都不会左右捲。
- headless Chromium（1366×768）截图每一页：登录、Reminders（Ready / Opened / Needs staff / Not appointments）、Conversations、Requests（Confirm 表单）、Settings 5 页、Staff accounts、My account；浏览器 console 没有错误。
- 1920、1024、400 宽：页面都不会左右捲（`scrollWidth` 和视窗一样宽）。
- 开发电脑（2026-10-13，Windows、`main` 的 PR #23）：「画面整理（D66）」15 项全部通过。

### 公共假期只导入诊所休的日子（D61，2026-10-12，开发电脑）

- `pytest` 300 passed、`npm test` 44 passed。
- 先在 `chatbot_dev` 删掉以前导入的 24 天（Phase 4a 的 23 天 + 测试加的 1 天）。
- *Import public holidays for 2026* → *Added 11 day(s)*：1 月 1 日 + 诊所给的 10 天，没有替代假（3 月 24 日、11 月 9 日）。
- *Import public holidays for 2027* → *Added 11 day(s)*：和诊所的名单一样（Deepavali 10 月 28 日：诊所漏写了，W59）。
- 加 `2026-09-02 Test closure`：`python -m app.cli 2026-09-02 PHANG S+P` → `CLINIC_CLOSED`；`python -m app.reminders_cli 2026-09-02` → Ready 0，25 个预约在 *Needs staff*（*Clinic is closed that day (Test closure)*）；删掉之后变回 `OK`（W56）。

### Reminders 换成 shadcn/ui（D83，2026-11-14，云端容器，只用假资料）

- 新套件（版本固定）：`radix-ui` 1.8.1、`class-variance-authority` 0.7.1、`clsx` 2.1.1、`tailwind-merge` 3.7.0、`lucide-react` 1.72.0；
  开发用 `tailwindcss` / `@tailwindcss/vite` 4.3.5、`tw-animate-css` 1.4.0；`npm audit --omit=dev`：0 vulnerabilities；
  `package-lock.json` 有 Windows 用的 `@tailwindcss/oxide-win32-x64-msvc`、`lightningcss-win32-x64-msvc`。
- shadcn 的网站（ui.shadcn.com）云端连不到：`src/components/ui/` 照 new-york v4 的原始码写（Button、Card、Badge、Alert、Tabs、Dialog、Textarea、Input、Label、Progress、Collapsible、Separator）。
- `npm test` → 66 passed（测试只改一行：*Not appointments* 原因后面不再有冒号）；`npm run build` 成功（JS 约 136 kB gzip，以前 102 kB）。
- headless Chromium（`REMINDER_SOURCE=demo`）：Reminders 1366 / 400 宽（Ready、打开 *Message*、Needs staff、Not appointments、Extra note 视窗），400 宽没有左右卷动；
  其他 6 个画面（Conversations、Requests、Settings、Staff accounts、My account、登录）和换之前的版本**逐像素比较一样**。
- 找到、已经改好：打开 *Message* 时消息挤在 *NO WA* 旁边很窄、旁边的卡片跟着变高 → 消息改成卡片下面整行、卡片各自的高度；*Needs staff* 卡片左边的黄线和圆角不搭 → 拿掉。

### 全部换成 shadcn/ui（D83，2026-11-14，云端容器，只用假资料）

- 选单（`App.tsx`）、共用元件（`components.tsx`，名字和参数不变）、登录、Conversations、Requests、Settings 5 块、Staff accounts、My account 都换成 shadcn/ui + Tailwind；
  `styles.css` 删掉，`index.css` 改成 Tailwind 的标准设定（有 preflight）；新加的元件：Table、NativeSelect、Checkbox / Radio、Switch、Avatar。
- `npm test` → 66 passed（测试没有改；测试环境加了 `ResizeObserver` 的替身，Radix 的 Switch 要用）；`npm run build` 成功。
- headless Chromium（`REMINDER_SOURCE=demo` + `python -m app.db.demo` 的假对话、假请求）1366 / 400 宽截图每一页、打开一段对话、*Entered in GPiS ✓* 视窗：没有整页左右卷动。
- 找到、已经改好：页面很长时选单的白色只到画面底 → 外面一层白到底；手机宽度医生表格的按钮叠成一直排 → 不换行、表格在卡片里左右拉；
  *Patient cancelled* 换行后靠右 → 靠左；密码栏的标题比别的栏低一点 → 对齐；*Slots & auto-confirm* 的卡片太宽 → 窄一点。
- 2026-11-14 卡片对齐（开发者要的）：*Reminders* 的 Ready / Needs staff、*Requests* 的卡片用 CSS subgrid（`CARD_GRID`、`CARD_ROWS_3/4`，在 `components/ui/card.tsx`），
  同一排每张卡片的每一块一样高、在同一个位置；Needs staff 没有号码的卡片也有最下面一行（*No WhatsApp number to stop.*）；
  headless Chromium 量过 Requests 3 张卡片按钮那一行的顶端都是 538px；400 宽一排一张照常；`npm test` 66 passed。
- 2026-11-14 *Reminders* 卡片的 **Message** 改成弹出视窗（开发者要的，和 *Extra note* 同一种 `Modal`）：整条消息、*Copy message*、**Done**（右上角 × 也是关）；
  `npm test` → 67 passed（新增：按 Message → 视窗里是整条消息 → Done 关掉）；headless Chromium 1366 / 400 宽看过、Esc 关得掉。

## 预约总览（D86）：测试清单

选单的 **Appointments**：像 GPiS 的 Appointment System 那样的表格，只用来看。没有新套件、没有改表。

先跑（开发电脑）：`backend/` 里 `pytest`（585 个），`frontend/` 里 `npm test`（82 个）、`npm run build`。

`.env` 用 `REMINDER_SOURCE=demo`（假资料），重开 uvicorn：

1. 按 *Appointments*：一开始是今天；右上角写 *Demo data* 和读的时间；背景的扫描线动大约 10 秒后停下。
   *Booked in GPiS* 和 *Waiting for clinic* 是大数字，右边是波浪图。
2. 按 *Tomorrow*、*Next 7 days*、左右箭头、改 *From* / *To*：表格跟着换。
3. *Search* 打 `patient c`、`0120000003`、`crown`：都找得到 Demo Patient C。
4. 按 *Confirmed*、*Canceled*，选一位 *Doctor*：行数和分页上的数字一样；*Clear filters* 全部回来。
5. 按表头 *Patient* 两次：A 到 Z，再 Z 到 A。
6. 有待确认的请求的那天（没有的话先跑 `python -m app.db.demo --request-for <自己的号码>`）：黄色底，按 *Waiting for clinic* 到 *Requests*。
7. 整页没有新增、修改、删除的按钮。
   波浪图：鼠标移上去显示那个时间几位病人；按一下，表格只剩那个时间，再按一下回来。*Next 7 days* 时按一天 → 打开那一天。

再改成读 `GPiS_Dev`（拿掉 `REMINDER_SOURCE=demo`，重开 uvicorn）：

8. 选 2026-09-02：*All* 的数目和 GPiS（或 SSMS 数那一天的行数）一样。**画面有真的病人名字，不要截图。**

云端容器（2026-12-24，PostgreSQL 16，只用假资料）：`pytest` 585 passed、`npm test` 78 passed、`npm run build` 成功；headless Chromium 1366 宽点过 Next 7 days、Next 30 days、All、Waiting for clinic，1024、400 宽不会左右捲。没有连过真的 GPiS。
