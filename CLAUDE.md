# Chatbot_Automation

牙医诊所的 **WhatsApp 预约系统**：病人用 WhatsApp 预约（不需要 App），AI Agent 代替客服自动回复，员工可以随时通过 Admin Platform 查看对话、接手、确认预约。

诊所现有的管理系统是 **GPiS**（.NET 桌面程序 + SQL Server Express），运行在诊所的一台 Windows 电脑上（称为"**主机**"）。本系统独立于 GPiS 之外，第一阶段**只读取** GPiS 的预约数据来判断空档。

## 文档索引

| 文件 | 内容 |
|---|---|
| [`docs/gpis-database.md`](docs/gpis-database.md) | GPiS 数据库：表、字段、跑过的 SQL、结果、待验证的问题 |
| [`docs/architecture.md`](docs/architecture.md) | 系统架构、技术选型、开发路线、人工介入设计；第 8 节：Phase 5b 预约提醒的设计（草稿）；第 9 节：A1 怎么读主机的方案比较；第 10 节：5c 接上诊所号码、第三方平台、费用和 Plan B（草稿）；第 11 节：Phase 6 AI Agent 的设计（草稿） |
| [`docs/decisions.md`](docs/decisions.md) | 做过的决定和原因、数据安全规则 |
| [`docs/clinic-workflow.md`](docs/clinic-workflow.md) | 营业时间、医生排班、staff 如何使用 GPiS 预约、Remarks 治疗代码、待确认问题 |
| [`sql/README.md`](sql/README.md) | Phase 1：查空档的 SQL、测试记录 |
| [`backend/README.md`](backend/README.md) | Phase 2：FastAPI 空档 API；Phase 3：PostgreSQL（安装、建表、改表结构的步骤）；Phase 4a：员工登录、Admin API；Phase 5a：WhatsApp（Meta 测试 App、tunnel、测试清单）；Phase 5b：预约提醒（名单、Open in WhatsApp、测试清单）；资料保留（A10：提醒 90 天后删掉、测试清单）；Phase 6a-1（遮证件号码）、6a-2a（`PENDING` 的请求算占用）、6a-2b（*Entered in GPiS ✓*、*To tell patient*）、6a-2c（自动确认）、6a-3a（AI 查空档的工具）、6a-3b（AI 找病人、建请求）、6b（AI 回复）、D82（提醒最后加的一段话），各有测试清单；对照步骤 |
| [`frontend/README.md`](frontend/README.md) | Phase 4b：Admin Platform 网页（React + TypeScript）：安装、启动、测试清单；全部换成 shadcn/ui（D83）的测试清单；预约总览（D86）的测试清单；画面整理（D66）的测试清单；员工账号的删除和看密码的眼睛（D75）、*To tell patient* 弹出视窗的测试清单 |
| [`docs/deploy-pc-b.md`](docs/deploy-pc-b.md) | 5b 试跑：装到柜台电脑 B（要准备什么、安装、自动启动、备份、检查、先在开发电脑演练和记录、更新、还原备份）；脚本在 `deploy/` |
| [`docs/pc-b-checklist.md`](docs/pc-b-checklist.md) | 去诊所装电脑 B 的打勾清单：出发前、传档案（Google Drive，不用 USB）、到了先看先问、B 和 A 的步骤和时间、B 不合要求 / 连不上 A 怎么办、离开前 |
| [`docs/deploy-pc-a.md`](docs/deploy-pc-a.md) | 电脑 A 当主机、B 用浏览器打开（D94）：先看 A 够不够、安装、https 证书和防火墙、B 怎么换过去、退回和移除 |
| [`docs/online-test.md`](docs/online-test.md) | 线上测试版（Render + Neon，D87）：只用浏览器的部署步骤、免费版的限制、有问题时怎么办；只有假资料 |

开始新 session 时先读这四个文件。

## 必须遵守的规则

1. **绝不在主机（诊所生产环境）上做测试**。主机上只允许只读查询和 `BACKUP ... WITH COPY_ONLY`。（例外：诊所同意建一个只读的 SQL 帐号，做法见 `docs/decisions.md` D52；诊所同意之后本系统可以装在主机，照 `docs/deploy-pc-a.md`，D94）
2. **所有开发和测试都在自己电脑上的 `GPiS_Dev` 测试数据库进行。**
3. 第一阶段对 GPiS **只读，不写入**。
4. **病人资料不能进入仓库、GitHub、AI 对话或云端。** 只处理表结构、设置表和统计数字；云端测试用假数据。截图也一样：先遮住病人名字、HP No、NRIC。
5. **不反编译 GPiS、不解密 `sa` 密码、不读取 `Tbl_User`。**
6. 仓库里不写入任何密码、连接字符串中的密码、access token（用环境变量 / `.env`，并加入 `.gitignore`）。

## 合作方式（2026-10-23 起）

开发者说「直接写」（2026-10-23，取代 2026-10-19 的「先问、开发者自己写」：问题太多、看不懂在问什么）：

1. 直接写程序、测试、文件，跑过测试再 commit。
2. 写完用简单的话说明：做了什么、为什么、开发者要在开发电脑测哪几项（指令照抄就能跑）。
3. 少问问题；真的要开发者决定的才问，一次一个，附建议的答案。
4. 会伤到资料的事（改表没加 migration、对 GPiS 写入、病人资料进仓库或 AI 对话）照旧马上指出。

## 当前进度（2026-10-15）

- [x] 确认 GPiS 使用 SQL Server 2012 Express，数据库名 `GPiS`
- [x] 导出表结构，找到预约表 `Tbl_CAH_Appointment` 及相关设置表
- [x] 在主机上 `COPY_ONLY` 备份成功
- [x] 备份经 7-Zip 加密后传到开发电脑：`D:\GPiS\GPiS_copy.bak`
- [x] 整理 staff 使用 GPiS 预约的方式和业务规则（`docs/clinic-workflow.md`）
- [x] 开发电脑安装 SQL Server 2025 Express + SSMS
- [x] 还原并改名为 `GPiS_Dev`
- [x] 统计查询 A（结果见 `docs/gpis-database.md` 第 6 节）
- [x] 统计查询 B（B1–B13，结果见 `docs/gpis-database.md`）
- [x] 统计查询 C（C1–C6，结果见 `docs/gpis-database.md`）
- [x] 诊所回答 `docs/clinic-workflow.md` 的新问题 W19–W27
- [x] 诊所已回答 `docs/clinic-workflow.md` 第 7 节的全部问题（W1–W18）
- [x] Phase 1 SQL 初版：`sql/check_available_slots.sql`、`sql/find_test_dates.sql`
- [x] Phase 1 测试：全部通过（记录见 `sql/README.md`）
- [x] Phase 2 初版：`backend/`（FastAPI `GET /availability`，假数据单元测试 39 个通过）
- [x] Phase 2 对照：开发电脑连 `GPiS_Dev`，10 个测试日期和 Phase 1 SQL 结果一致（记录见 `backend/README.md`）
- [x] Phase 3 初版：`backend/app/db/`（PostgreSQL 12 张表 + Alembic migration；诊所设置搬进数据库；云端容器 PostgreSQL 16 上 104 个测试通过，全部假数据）
- [x] Phase 3 对照：开发电脑装 PostgreSQL 18，`pytest` 104 个通过、没有 skipped；10 个测试日期结果和 Phase 2 一样（记录见 `backend/README.md`）
- [x] Phase 4a 初版：员工登录（ADMIN / STAFF）+ Admin API（`backend/app/api/`，migration `0002`；云端容器 131 个测试通过，全部假数据）
- [x] Phase 4a 测试：开发电脑 `0002 (head)`，`pytest` 131 个通过、没有 skipped，`/docs` 登录试用 5 项正常（记录见 `backend/README.md`）
- [x] Phase 4a 合并进 `main`（PR #8）
- [x] Phase 4b 初版：`frontend/`（React + TypeScript + Vite，英文画面；Vite proxy 把 `/api` 转给 FastAPI；Vitest 31 个测试通过；云端容器用 Node 22.13 和浏览器点过测试清单，全部假数据）
- [x] 补上漏掉的疗程代码 `ISSUE CROWN`、`ISSUE BRIDGE`；牙冠、牙桥算多步骤疗程（类别 `CROWN`、`BRIDGE`，W28–W30、D33）
- [x] Phase 4b 测试：开发电脑（Node.js v22.13.0）照 `frontend/README.md` 的条件和测试清单全部通过（记录见 `frontend/README.md`）
- [x] Phase 4b 合并进 `main`（PR #9）
- [x] Phase 5a 初版：WhatsApp webhook（`backend/app/webhook_main.py`，port 8001）、员工回复、送达状态（migration `0003`）；开发只用 Meta 测试号码 + allowlist（D34–D38）；云端 `pytest` 161 个、Vitest 35 个通过，全部假数据
- [x] Phase 5a 设定检查：`python -m app.whatsapp_check`（问 Meta + 经 tunnel 打一次 webhook，找出手机消息没送来的原因；也查 token 能不能发消息）；`pytest` 183 个
- [x] Phase 5a 测试：开发电脑（Meta 测试 App 在自己的测试 portfolio，token 用 System User 的，D39）：`0003 (head)`，`pytest` 183 个、`npm test` 35 个通过，`npm run build` 成功，测试清单 1–7 项全部通过（记录见 `backend/README.md`）
- [x] Phase 5a 合并进 `main`（PR #10）
- [x] Phase 5b 设计草稿（只有文档，没有程序）：预约前一天用 WhatsApp 模板消息提醒病人（`docs/architecture.md` 第 8 节、D40–D47）；要问诊所 W31–W45（给诊所的中英对照问卷在 claude.ai 上，不在仓库）
- [x] 诊所回答第一轮问卷（2026-10-08）：W31–W39、W41–W45 已回答，设计照着改（D48 第一版没有按钮、D49 家人合成 `NAME: A & B`、D50 戴牙的预约要有 `*C` 才发）
- [x] A1 方案比较草稿（`docs/architecture.md` 第 9 节）：建议先在诊所放一台专用小电脑跑本系统，经局域网只读读主机
- [x] 第二轮问卷整理好（中英对照，在 claude.ai 上）：W40a–d（病人同意，附登记表例句）、W46–W47（提醒）、W48–W53（A1）；已知柜台 2 台电脑，主机 A 24 小时开着
- [x] 诊所回答第二轮问卷（2026-10-08）：诊所不能放新电脑 → 5b 先装在柜台另一台电脑（D53）；同意在主机 A 开只读帐号（D52）；`VENEER` 也要 `*C`（D51）；旧病人的同意是「告知」不是「问同意」，要请律师看（`architecture.md` 8.8）
- [x] W40b：纸本是每天一张、所有病人一起签的签名表，没有写 WhatsApp → 在签名表加一句 WhatsApp 的同意，不同意的写 `NO WA`（D55）
- [x] 诊所回答 W54（B 下班有时候关、有时候不关）、W55（签名表加了 WhatsApp 的同意）、W58（B 的 WhatsApp Desktop 登入诊所的号码；员工现在用手机发提醒）（2026-10-13）
- [x] Phase 5b 第一步程序：Reminders 页面（只看名单）+ Open in WhatsApp（`backend/app/reminders.py`、`api/reminders.py`、`reminders_cli.py`，`frontend/src/pages/RemindersPage.tsx`）；没有改数据库；云端 `pytest` 255 个、Vitest 41 个通过，headless Chromium 用假资料点过，全部假数据
- [x] Phase 5b 第一步：开发电脑测试第 1–10 项全部通过（`--check-gpis` OK、4 个测试日期和以前的结果一致、假资料的 Open in WhatsApp 正常，2026-10-09；记录见 `backend/README.md`）
- [x] 测试时找到 `C/UP AFTER ISSUE DENTURE`（装好之后的检查）被当成要等技工所 → `AFTER` 后面的戴牙代码不算（D57）；`pytest` 261 个
- [x] GPiS 的名字后面有的带 `(P)`：名单和消息里拿掉最后的 `(P)`、`(G)`（D56）；`pytest` 257 个
- [x] Phase 5b 第一步合并进 `main`（PR #13）
- [x] Phase 5b 第二步程序：`reminders` 表（按过 Open in WhatsApp 记下来、*Mark as not sent*、按过之后 GPiS 改了会提醒）+ *NO WA*（号码 opt-out，D55）；migration `0004`（D58）；云端 `pytest` 272 个、Vitest 44 个通过，headless Chromium 用假资料点过
- [x] Phase 5b 第二步：开发电脑测试 8 项全部通过（`0004 (head)`、`pytest` 272 个、`npm test` 44 个，2026-10-09；记录见 `backend/README.md`）
- [x] Phase 5b 第二步合并进 `main`（PR #14）
- [x] W51：柜台另一台的 GPiS 用 `sa` 经局域网连 `<主机A的IP>\SQLEXPRESS` → A 不用改设定，只要加只读帐号
- [x] 只读帐号脚本：`sql/create_readonly_login.sql`、`drop_readonly_login.sql`；读主机的 `GPiS` 时帐号不是只读就拒绝（D59）；`--check-gpis` 检查帐号；云端 `pytest` 289 个（SQL 脚本在云端没有 SQL Server 可以跑）
- [x] 只读帐号：开发电脑测试 6 项全部通过（2026-10-11，记录见 `sql/README.md`）
- [x] 测试时找到 GPiS 把 `CREATE TABLE`、`CREATE PROCEDURE`、`BACKUP DATABASE` 等给了 `public`（每个帐号都有，主机 A 也一样）→ 脚本数据库层 `DENY`、其他 201 个表和视图 `DENY SELECT`、最后自己检查；`--check-gpis` 也查 `BACKUP`（D60）；`sqlcmd` 要加 `-C -f 65001`；云端 `pytest` 294 个
- [x] 只读帐号（D59、D60）和测试记录合并进 `main`（PR #15、#16）
- [x] 诊所给了 2026 年休息的公共假期（Johor，10 种）：*Import public holidays* 改成只导入这 10 种，替代假不导入（D61）；要问 W56（替代假）、W57（2027 农历新年多休）；云端 `pytest` 296 个、Vitest 44 个
- [x] 诊所回答 W56（替代假不休；临时休息的日子员工自己加、自己通知病人）、W57（2027 年的名单：多了 New Year's Day、农历新年不多休）、W59（2027 的 Deepavali 是漏写的）→ 导入每年加上 1 月 1 日（D61）
- [x] 假期：开发电脑测试通过（2026-10-12，2026、2027 年各导入 11 天，和诊所的名单一样；临时休息日不能约、已有的预约进 *Needs staff*；记录见 `frontend/README.md`）；`chatbot_dev` 已经照新规则重新导入
- [x] 装到电脑 B 的文件和脚本（草稿）：`docs/deploy-pc-b.md`、`deploy/`（做安装包、登入自动启动、开机备份）；FastAPI 也提供网页、只听 `127.0.0.1`（D62）；要问 W58（B 上的 WhatsApp Desktop）；云端 `pytest` 300 个；PowerShell 脚本只在云端检查过语法
- [x] 假期（D61）和电脑 B 的安装草稿（D62）合并进 `main`（PR #17）
- [x] 开发电脑照 `docs/deploy-pc-b.md` 第 8 节演练（2026-10-12，记录在第 8 节）：第 7 节 1–7 项、停止 / 自己重开、还原备份全部通过；演练前改了：uvicorn 停了由 `start-chatbot.ps1` 自己重开、加 `stop-chatbot.ps1`；演练找到：只用 `Stop-ScheduledTask` 停不干净、B 要装 Python 3.11.9（不是 3.12）和固定版本 `backend/requirements-lock.txt`、加还原备份的步骤（第 10 节）（D63）；已经清理干净
- [x] 演练的修改和记录（D63）合并进 `main`（PR #18）
- [x] 开发电脑重设 `postgres` 的密码（2026-10-12，系统管理员视窗：暂时只让本机的 `postgres` 不用密码 → `\password` → 改回来；新密码在密码管理器）
- [x] 去诊所装电脑 B 的清单（`docs/pc-b-checklist.md`）；顺便改：B 装 PostgreSQL 18、第 7 节第 5 项按过要 *Mark as not sent*、第 6 项在 B 上测（不用 A 的浏览器）、`chatbot_reader` 的密码用密码管理器产生（A 上要看着打）、连 A 有 SSL / TLS 错误时只改 B（`Encrypt=no` → ODBC Driver 17）；合并进 `main`（PR #20）
- [x] 电脑 B 安装第一天（2026-10-12，记录在 `docs/deploy-pc-b.md` 第 11 节）：没带 USB → zip 经 Google Drive 链接下载；ODBC 18、PostgreSQL 18、python.org 的 Python 3.11.9（B 本来有 Store 的 3.11 和 3.12.0，不动、不加 PATH）、`0004`、共用帐号 `admin` / `staff`、假资料（`REMINDER_SOURCE=demo`）、自动启动都好了；A 的只读帐号还没建。找到：`requirements-lock.txt` 的中文说明让英文 Windows 的 pip 读不了 → 改成只有 ASCII、加测试；Store 的 Python、*Python install manager* 不能用
- [x] 电脑 B 第二天（2026-10-13，记录在 `docs/deploy-pc-b.md` 第 11 节）：第一天剩下的都通过（重开机、假期 2026 / 2027 各 11 天、`staff` 登入、清理）；主机 A 建好 `chatbot_reader`（`.sql` 经 Drive 链接在 A 下载，D64；第三次才成功，前两次没有建任何东西）；B 接 A：`--check-gpis` 两个 `[OK]`（ODBC 18 连 SQL Server 2012 没有 TLS 问题）；10-14 的名单 13 个和 GPiS 一样；*Open in WhatsApp* 试过、按回 *Not sent*；A 上的 `COPY_ONLY` 备份删了、私人网盘已登出；B 装了 Windows Terminal（中文显示）；记录合并进 `main`（PR #22）
- [x] 不做 1–2 星期的对照试跑（W42）：2026-10-13 起员工直接按 *Open in WhatsApp* 发（D65）；头一两个星期发之前在 GPiS 扫一眼明天的预约，对不上的记下日期、时间、医生（不记名字、号码）
- [x] Admin Platform 画面整理初版（D66）：左边选单（☰ 收成只有图示；窄的萤幕 ☰ 打开）、登录后先到 Reminders、提醒名单一个号码一张卡片、一排 3 张 + 「Opened in WhatsApp: x of y」、每页统一的标题和说明、表格 / 表单 / 提醒框统一样式（还是不用 UI 套件，D30）；云端 `npm test` 47 个，headless Chromium 截图每一页（1920 / 1366 / 1024 / 400 宽），全部假资料
- [x] D65 和画面整理（D66）合并进 `main`（PR #23）
- [x] 画面整理：开发电脑照 `frontend/README.md`「画面整理（D66）」的 15 项全部通过（2026-10-13）
- [x] 电脑 B 更新到 PR #23 的版本（2026-10-13，`16655f6`；记录在 `docs/deploy-pc-b.md` 第 11 节）：`--check-gpis` 两个 `[OK]`、明天的名单数目和 GPiS 一样、登入后到 Reminders；旧文件夹改名失败（Access denied），新版直接盖在原来的文件夹（只改网页，所以可以），第 9 节加了「改名失败就停下来」；记录合并进 `main`（PR #24）
- [x] 不用 USB（D64）：zip 和 A 的 `create_readonly_login.sql` 都经 Google Drive 链接，在 B / A 的 InPrivate 视窗下载（不登入）、对 hash、用完就删；文件照着改；第一天的记录、`requirements-lock.txt` 的修正和 D64 合并进 `main`（PR #21）
- [x] Phase 5b 设计 + A1 合并进 `main`（PR #11）
- [x] 5c 的 Plan B、第三方平台、Meta 的费用（2026-10-01 起 24 小时内的消息也收费）整理进 `docs/architecture.md` 第 10 节；5b 加「Open in WhatsApp」按钮，不用等 5c（D54）
- [x] 清理网盘中转文件（2026-10-13：Drive 上的 zip 删了、垃圾桶清空了）
- [x] A10 提醒的保留期限（D67）初版：预约日期过了 90 天的 `reminders` 整行删掉、只留每天的数目（`reminder_stats`，migration `0005`）；*NO WA* 的号码一直留，改回照常、没有对话的号码删掉；B 每次登入先备份、**备份成功才清理**（`python -m app.retention`，`--dry-run`、`--stats`），备份超过 30 天的也删；`/api` 加 `Cache-Control: no-store`（headless Chromium：假名字在浏览器快取里 2 个档案 → 0 个）；要问诊所 W60；云端 `pytest` 316 个、Vitest 47 个，PowerShell 只在云端用 PowerShell 7 试过，全部假数据
- [x] A10：开发电脑测试 10 项全部通过（2026-10-13，Windows PowerShell 5.1；记录见 `backend/README.md`）：`0005 (head)`、`pytest` 316 个、`npm test` 47 个；没有 pgpass 时备份失败、不清理；有了之后先备份再删 1 条、40 天前的假备份删了、`reminder_stats` 累加成 `2 | 1 | 4`；`no-store`；已经清理干净。找到：开发电脑的 `psql` 不在 PATH（用完整路径 `$psql`）、过了半夜 `CURRENT_DATE` 会变 → 清单改了
- [x] A10（D67）和开发电脑的测试记录合并进 `main`（PR #26）
- [x] B 的 uvicorn 日志「留最新 14 个」其实没有在删：删的那一行在 uvicorn 停了之后，关机、`stop-chatbot.ps1` 都会连脚本一起停掉、轮不到 → 改成**启动前**删（`deploy/start-chatbot.ps1`）；PowerShell 7 用假档案跑过脚本里的那一段（20 个旧的、启动 4 次 → 剩 14 个）；开发电脑 Windows PowerShell 5.1 试过（2026-10-14：20 个假日志 → 启动一次剩 14 个，最旧的是 `0908`）；合并进 `main`（PR #27）
- [x] 开发电脑找到：按了 *Open in WhatsApp* → *Needs staff* 分页 → 回 *Ready*，卡片变回 *To send*（*Refresh* 才对；后端有记下来，是画面的问题）→ 按过的结果改放在整个页面、不放在卡片里（`RemindersPage.tsx`）；没有改后端、没有改表；云端 `npm test` 48 个，headless Chromium 照步骤点过（记录见 `backend/README.md`）；开发电脑测试 3 项全部通过（2026-10-14）；合并进 `main`（PR #28）
- [x] 电脑 B 更新到 `4f8935b`（2026-10-14，和 `main` 的 `92e23aa` 程序一样；记录在 `docs/deploy-pc-b.md` 第 11 节）：切分页的修正、uvicorn 日志的修正、A10 都装好了；hash 对、`.old` 改名成功、`--check-gpis` 两个 `[OK]`、`start.log` 备份 → 清理删了 0 条 → uvicorn 启动、日志 11 个。找到：B 之前已经是 `afb06e8` / `0005`（没有记录）；第 9 节加了改表前手动备份、`Test-Path` 是 `True` 就停
- [x] 5c 的比较（2026-10-14，D68）：**提醒继续手动**，不为提醒接 5c（省的时间不够付费用）；5c 等 Phase 6 的 AI 才接，选只给 API、支持 Coexistence 的 BSP；不自己当 Tech Provider（要验证自己的公司）；全部用诊所的名义，开发者当管理员；刚开始不做商家验证（要的时候用 SSM + 水电费单 / 银行月结单）；Coexistence 之后 B 的 WhatsApp for Windows 不支持
- [x] Phase 6 设计草稿（只有文件，没有程序）：`docs/architecture.md` 第 11 节（AI 推荐时段、员工先输入 GPiS 再按 *Confirm*；A8 的做法；工具只回最少资料；转员工的情况；病人资料和 AI 公司 A11；默认 Claude Opus 5.5 和费用粗估；分 6a–6d）；要问诊所 W61–W71；病人传了 IC / 护照号码：存之前遮掉后面 6 位、留生日（D69），要问 W72；员工在 GPiS 输入后，系统营业时间每 3 分钟自动找（同病人、同日、同时段、同医生）→ `CONFIRMED` + 自动通知病人，新病人、改了时间的员工按 *Entered in GPiS ✓*；超过 24 小时系统传不了的，页面标「要通知」，员工自己通知后按 *Patient told ✓*（D70）
- [x] Phase 6 设计、D68–D70 合并进 `main`（PR #30）
- [x] Phase 6a-1 初版：病人传的 IC / 护照号码，webhook 存之前遮掉后面 6 位（`backend/app/redact.py`，D69）；没有改表、不用更新 B；云端 `pytest` 351 个（新增 35 个，全部假号码）；开发电脑测试 5 项全部通过（2026-10-15，Meta 测试号码 + 自己的手机、假号码：画面、数据库、日志都没有完整的号码；记录见 `backend/README.md`）；合并进 `main`（PR #31）
- [x] 确认请求的两种方式（D71，修改 D70；只有文件，没有程序）：整理了 31 种出错的情况（确认错、一直 `PENDING`、占位算错、通知出问题、系统停了没人知道、人的操作）→ ① 员工在 GPiS 输入后按 *Entered in GPiS ✓*，系统当场查一次 GPiS、员工点选是哪一个预约（找不到不能确认；新病人顺便记下 `ContactID`）；② **自动确认**是 Settings 的开关，**默认关、只有 ADMIN 能改**，打开后每 3 分钟找，除了同病人、同日、同时段、同医生，还要疗程、时长一样、建请求时那天还没有预约；页面显示「上次成功查 GPiS」，超过 15 分钟红字；没发出去的确认不重发、放进「要通知」
- [x] Phase 6a-2a 初版：本系统 `PENDING` 的请求查空档时算占用（A8；`availability.py` 多一个来源 `HeldRequest`，`db/appointment_requests.held_requests`）；只算有医生、日期、时段的，60 分钟的封住下一格；`/availability` 多 `requests`，`requests=false` / `python -m app.cli … --gpis-only` 只看 GPiS（和 SQL 对照用）；没有改表、没有改网页、不用更新 B；云端 `pytest` 364 个，全部假数据；开发电脑测试 9 项全部通过（2026-10-15：`pytest` 364 个；`--gpis-only` 的 T6、T8 和以前一样；假资料 PHANG 10-09 16:00、GOH 10-10 10:00 的请求各算 1 人，别的医生不算；`/docs` 没有名字；记录见 `backend/README.md`）
- [x] Phase 6a-2a 和 D71 开 PR（PR #32）
- [x] Phase 6a-2b 初版（D71 ①、D72）：*Requests* 的 **Entered in GPiS ✓** 当场只读查 GPiS 那一天的预约（只有时间、名字、医生，和请求一样的排最上面），员工点选 → 再读一次 GPiS 才确认（一个 GPiS 预约只确认一个请求；新病人记下 `ContactID`）→ 马上经 WhatsApp 发确认消息；发不了的在新分页 **To tell patient**（写原因、*Open in WhatsApp* / *Copy message* / **Patient told ✓**），不自动重发；读 `GPiS_Dev` 时不发；migration `0006`；`python -m app.db.demo --request-for <号码>`；B 暂时不用更新；云端 `pytest` 390 个、Vitest 50 个，headless Chromium 用假资料点过
- [x] 6a-2b 开发电脑测试全部通过（2026-10-17，记录见 `backend/README.md`）：`pytest` 392 个、`npm test` 51 个；自己的手机收到确认消息；超过 24 小时 → *To tell patient* → *Patient told*；读 `GPiS_Dev` 不发、10-09 2 行、09-02 PHANG 25 行。测试时改（D73）：确认消息改成 `好的哟，已经帮你预约了哦😊` / `Okay, your appointment is booked 😊` + 预约资料；加 *Back to pending*（取消、拒绝按错可以改回）；名单改成画面中间的弹出视窗
- [x] 6a-2a、6a-2b、D71–D73 合并进 `main`（PR #32）
- [x] Phase 6a-2c 初版（D71 ②、D74）：*Settings → Slots & auto-confirm* 的开关（默认关、只有 ADMIN 能改）；Admin API 里背景每 3 分钟（9:00–17:30），系统第一次看到请求时记下那天有没有预约，之后同病人、同日、同时段、同医生、同疗程、同时长、只对上一个才自动确认 + 发消息；读 `GPiS_Dev` 不跑；*Requests* 上面一行显示上次查 GPiS，15 分钟没成功红字；migration `0007`；`python -m app.auto_confirm --dry-run / --once`、`python -m app.db.demo --auto-confirm-demo <号码>`；云端 `pytest` 427 个、Vitest 58 个，headless Chromium 用假资料点过
- [x] 员工账号（D75）：所有密码栏加看密码的眼睛；*Staff accounts* 加 **Delete**（只删没用过的账号，用过的写原因、请改用停用；自己、最后一个 ADMIN 不能删）；云端 `pytest` 429 个、Vitest 60 个，headless Chromium 点过；和 6a-2c 一起在 PR #33
- [x] *To tell patient* 的卡片只放主要资料，原因、消息、*Open in WhatsApp* / *Copy message* / *Patient told ✓* 改放在弹出视窗（按 **Tell the patient**，和 *Entered in GPiS ✓* 共用 `Modal`，D73 ③）；Vitest 60 个，headless Chromium 1366 / 400 宽看过；在 PR #33
- [x] *Settings → Slots & auto-confirm* 的勾选框改成 on / off 开关（绿色 / 灰色，照 iOS 设定的排法：名字在左、开关在右；关的时候不显示说明；`Switch` 元件；拨了还是要按 **Save**）；`backend/README.md` 6a-2c 清单第 2、3、10 项照着改；在 PR #33
- [x] 员工反馈提醒（2026-10-20）：明天的预约是 `Closed`（病人记错日子提前来了）→ 不提醒，只算在 *Not appointments*（D76，空档不变）；Remarks `ISSUE D(P)` 没有 `*C` 却在 *Ready* → `ISSUE D` 也要 `*C`（D77）；开发电脑 `pytest` 433 个通过（09-02：`Closed (patient already came) 26`；10-09 READY 2 条）；B 还没更新
- [x] Phase 6a-3a 初版（D78，开发者说「直接开发」）：`backend/app/ai_tools.py` 两个 AI 工具 `check_available_slots`、`find_next_available`（检查 AI 给的参数 → 读 GPiS / PostgreSQL → 原来的空档计算 → 只回时间）；`python -m app.ai_tools check / next` 在终端试；没有改表、没有改网页、不用更新 B；云端 `pytest` 470 个，全部假数据
- [x] 6a-3a 开发电脑测试 6 项全部通过（2026-10-23，`GPiS_Dev`；`pytest` 470 个；`GPiS_Dev` 明天以后没有预约，有人的时间由假资料测试确认；记录见 `backend/README.md`）
- [x] Phase 6a-3b 初版（D79）：`find_patients`（只查这段对话的号码：GPiS 预约记录的 HPNo + 本系统的新病人；`GPiS_Dev` 名字不给 AI）、`get_treatment_doctor`（多步骤疗程过去 2 年最近一次的医生）、`create_appointment_request`（再检查一次 + 锁住那天那位医生 + 同一天一个 `PENDING`）；`python -m app.ai_tools patients / doctor / book`；`REMINDER_SOURCE=demo` 有假的病人；没有改表、没有改网页、不用更新 B、`chatbot_reader` 不用改；云端 `pytest` 505 个，全部假数据
- [x] 6a-3b 开发电脑测试 9 项全部通过（2026-10-26；记录见 `backend/README.md`）
- [x] 电脑 B 更新到 `605af12`（2026-10-28，记录在 `docs/deploy-pc-b.md` 第 11 节）：D76、D77（员工 10-20 的反馈）、6a-2b / 6a-2c / D75 / 6a-3、改表 `0005` → `0007`；`--check-gpis` 两个 `[OK]`、`start.log` 正常、网页 5 项通过、自动确认 Off。改名被 `explorer.exe` 挡住 → 重新启动 *Windows Explorer*，第 9 节加了做法、解压改用 `Expand-Archive`；改表后的 `alembic current`、手动备份的结果下次补看
- [x] W61–W72 开发者回答（2026-10-28，记在 `docs/clinic-workflow.md`，决定 D80）：AI 不主动说是 AI（被问时不说是真人）、先不改签名表（上线前请律师看 PDPA）、回答价钱（要价目表）、急症安排最近的时间 + 转员工、一天 20–30 个、三种语言、B 每天上班一定开机、下班大多会关（不关的晚上 AI 回到 9PM）、老板付费、员工用手机回复 AI 就停、IC 用来分辨同名的病人
- [x] Phase 6b 初版（D81）：`backend/app/ai_agent.py`：webhook 回完 Meta 在背景让 AI 回（同一段对话一次一个）；先检查 AI 开关、BOT、允许名单、9AM–9PM，不符合就转员工、不送去 AI；对话最近 40 条 + 诊所资料 + 6a-3 的工具 + `hand_over_to_human`；照 D80 说话；出问题一律转员工；`AI_MODEL`（默认 `claude-opus-5-5`）、`AI_EFFORT`、`ANTHROPIC_API_KEY` 在 `.env`；新套件 `anthropic` 2.3.0；没有改表、没有改网页、不用更新 B；云端 `pytest` 529 个（假的 Claude，不连 Anthropic）；开发电脑第一次试（2026-11-01）：旧的测试对话是 *Human* 要先 *Hand back to AI*；照开发者改：打招呼回固定选单（照病人的语言，只用一种）、不自我介绍、员工的消息在给 AI 的对话前面加 `[Staff]`（AI 把 6a-2c 的确认消息当成自己说的、去更正）、对话页的标题固定在上面、回复格子固定在下面；病人要改时间 / 取消，AI 原本一律转员工 → 这段对话自己的 `PENDING` 请求 AI 自己改（`list_requests`、`cancel_appointment_request`、`create_appointment_request` 加 `replaces_request_id`：新的存好才取消旧的），已经 `CONFIRMED` 的才转员工；9PM 后的消息隔天 9AM 起由 AI 接着回（webhook 小程序每 5 分钟看一次 `AFTER_HOURS` 转员工、员工还没回复或接手、23 小时内的对话 → 交回 AI，先说抱歉回晚了；晚上的自动回复用诊所 WhatsApp App 原本的 away message，5c 上线时要关掉 App 的 greeting、对好 away message 的时间，不然会回两次）；一则消息只用一种语言（照病人最新一句有字的，`ok`、`yes`、`2` 不算）、最多 3 行、确认只说一句（改时间只说改了什么）；还是会双语（AI 照抄英文例句）→ 改成程序判断语言（病人最新一句有中文字 = 中文；英文 / 马来文看常用字；`ok`、`yes`、`2`、名字看不出来就沿用前一句），每次明确告诉 AI 只用这一种；对话页打开时跳到最新的消息；`pytest` 559 个、Vitest 61 个；开发电脑 6b 清单 1–5（含 4b 改时间、4c 取消）通过（2026-11-02，记录见 `backend/README.md`），6–11 还没测；价目表（D84）：`clinic_settings.price_info`（migration `0009`）、*Settings → Prices*（ADMIN 改），AI 问价钱照表回答，表上没有的才转员工；`pytest` 562 个、Vitest 63 个
- [x] 提醒消息最后加的一段话（D82，开发者 2026-11-14 要的）：*Reminders* 页面上面的 **Extra note** 按钮开弹出视窗（例 *Feel free to pay cash*；视窗下面 **Preview** 边打边看整条消息），每位员工都能改、记下谁改的，每条提醒消息最后空一行加上；空的 = 不加；`clinic_settings` 加 3 栏（migration `0008`）；云端 `pytest` 535 个、Vitest 66 个（弹出视窗 + 预览），headless Chromium 用假资料点过；要在开发电脑照 `backend/README.md`「D82 完成的条件」测 10 项，B 要升到 `0008`
- [x] Admin Platform 换成 shadcn/ui（D83，修改 D30；开发者 2026-11-14 要的）：先换 Reminders 给开发者看，开发者说「全部换」→ **所有页面都换了**、`styles.css` 删掉，Tailwind 4 标准设定 + Radix（`src/components/ui/`，照 shadcn new-york v4 写，云端连不到 shadcn 的网站），颜色还是诊所的青绿色；66 个测试没有改；headless Chromium 1366 / 400 宽看过每一页；要在开发电脑 `npm ci` 后照 `frontend/README.md`「全部换成 shadcn/ui（D83）」测 13 项（卡片每一排对齐：CSS subgrid；提醒卡片的 *Message* 是弹出视窗；Vitest 67 个）；更新 B 只是网页（D82 的 `0008` 也要升）
- [x] 线上测试版初版（D87，2026-12-24）：`Dockerfile` + `app/online.py`、`app/online_main.py`（网页、API、webhook 合成一个程序）、登入次数限制 `LOGIN_LIMIT`（默认关）、没有 GPiS 时空档用假资料；没有改表、不用更新 B；云端 `pytest` 600 个，用 image 跑过；开发者要照 `docs/online-test.md` 开 Render、Neon
- [x] AI 漏回病人消息（D85，2026-12-24）：AI 写回复时病人再传的消息会漏 → 对话记着 AI 看到哪一条（`conversations.ai_read_message_id`，migration `0010`）；同时把 PR #37 合并后才推上去、没有进 `main` 的 11 个 commit（选单、语言、改 / 取消请求、9AM 接着回、价目表）合进来，价目表的 migration 改成 `0009`（和 `main` 的 `0008` 撞号）、决定改成 D84；云端 `pytest` 576 个、Vitest 70 个；要在开发电脑照 `backend/README.md`「合并进最新的 `main`、漏回消息的修正」更新，再测 6b 清单 6–11（多了 9c）
- [x] 电脑 B 更新到 `f287264`（2026-11-14，D82 + D83，改表 `0007` → `0008`；记录在 `docs/deploy-pc-b.md` 第 11 节）：第一次开成 Command Prompt、第一次解压的是旧版（没有 `0008`，数据库没动）→ 用 PowerShell、`chatbot-f287264.zip` 重做 → `0008 (head)`；10-28 的 `0007 (head)` 也确认了；`start.log`、`--check-gpis` 正常，网页 7 项全部对、`.old` 删了；第 9 节加了：只用 PowerShell、zip 写完整档名、解压后看 `VERSION.txt`、改表要看到 `Running upgrade`
- [x] 预约总览页面 *Appointments*（D86，开发者 2026-12-24 要的）：像 GPiS 那样的表格，只用来看；GPiS 的预约 + 本系统待确认的请求；日期、状态、医生、搜寻、排序；`GET /api/appointments` 用提醒同一条只读 SELECT，没有改表、不用改主机 A 的帐号；云端 `pytest` 585 个、Vitest 78 个，headless Chromium 用假资料点过；要在开发电脑照 `frontend/README.md`「预约总览（D86）」测 8 项
- [x] 预约总览的新外观 + Admin Platform 换成天蓝色（D88，2026-12-26，开发者看预览选的）：玻璃卡片、波浪图、React Bits 的 Scanner 背景（动大约 10 秒就停）；没有新套件、没有改后端；云端 Vitest 82 个，headless Chromium 用假资料点过
- [x] 电脑 A 当主机、B 用浏览器打开（D94，2027-01-01）的程序、安装包、步骤：`app/serve.py`、`make_cert.py`、`no_wa.py`、`deploy/open-for-pc-b.ps1`、`trust-pc-a.ps1`；没有改表；云端 `pytest` 623 个，Chromium 经 https 登录过；2027-01-02 诊所同意，A 装好了（只有 A 自己打得开，记录在 `docs/deploy-pc-a.md` 第 10 节），**B 还没换过去**
- [x] 换机程序 `deploy/switch/`（D95，2027-01-02）：连点 4 个档案把 B 换到 A，设定、NO WA、发过的提醒自动抄；没有改表；GitHub 的 Windows 上用假资料从头跑过；2027-01-02 在诊所用到第 3 步，B 打得开 A；B 的旧系统停了没有，还没回报
- [x] 「打不开就点这个」`deploy/switch/Fix_Clinic-Admin.cmd`（D96，2027-01-02）：A、B 同一个，自己检查、能修的自己修；GitHub 的 Windows 上把数据库、程序、防火墙弄坏再修好过；还没在诊所用过

## 下一步

1. 员工用 *Open in WhatsApp* 发（D65，2026-10-13 起）：一两个星期后问员工名单有没有漏掉的、*Needs staff* 有没有处理（只问日期、时间、医生，不要截图）；对不上的记下来，回来一起找原因。
2. 画面整理（D66，PR #23）：B 已经更新（2026-10-13）。和第 1 项一起，一两个星期后问员工新画面（卡片、☰）好不好用。画面还是英文（D24）。
3. A10（D67）：B 已经是 `0008`（2026-11-14，包含 A10 的 `0005`）。问诊所 W60（90 天可以吗）。B 2027-01-13 之前每次都是 `删了 0 条`；那之后看一次 `start.log`，确认第一次真的删了。
4. 更新电脑 B（上次：2026-11-14，`f287264`、`0008`，网页 7 项都对）：照 `docs/deploy-pc-b.md` 第 9 节（zip 经 Google Drive 链接、对 hash，D64）；更新前先在开发电脑跑过测试。B 上**不跑测试**，读的是主机 A 的正式资料。第一版模板没有按钮（D48）；真的用 Cloud API 发只用假的预约来源 + Meta 测试号码 + 允许名单（D44）。每次测 WhatsApp：cloudflared 重开后要改 Meta 的 *Callback URL*；System User 的 token 60 天失效（D39）；有问题先跑 `python -m app.whatsapp_check`。
5. Phase 6（AI）：6a-1（遮证件号码）已经合并（PR #31，不用更新 B）；6a-2a 开发电脑测试通过（PR #32）；6a-2a、6a-2b 已经合并（PR #32）；6a-2c（自动确认，D71 ②、D74）程序好了，要在开发电脑照 `backend/README.md`「6a-2c 完成的条件」测 10 项（要升到 `0007`），员工账号的眼睛 / 删除照 `frontend/README.md`（D75）测 7 项；6a-3a（查空档的工具，D78）开发电脑测试通过（2026-10-23）；6a-3b（找病人、原来的医生、建请求，D79）开发电脑测试通过（2026-10-26）；6a-3 完成后是 6b（接 AI，要等 W62）。不做「员工手动建请求」（2026-10-19：员工看了 WhatsApp 直接去 GPiS 约比较快；请求只由 AI 建）。自动确认先关着，员工按一段时间、ADMIN 觉得对得上再打开；B 已经是 `0008`（2026-11-14；10-28 的 `0007` 也确认了）。W61–W72 已回答（D80）；6b（接 AI，D81）程序好了，拿到自己的 API key 后照 `backend/README.md`「6b 完成的条件」测 11 项（只用假资料 + 自己的手机 + 允许名单）；接着 6c（Requests 页面配合 AI）、6d（假对话测试集，比较模型）；价目表已经放进 *Settings → Prices*（D84，2026-11-04）；要确认智慧牙三个价钱各是哪一种、哈雷固定器两排的价钱（现在这两个转员工）；B 下次更新要升到 `0010`；上线前请律师看 PDPA 通知 / 跨境传送（W62）。提醒继续手动（D68）；5c 等 AI 要上线才接（BSP + Coexistence，老板签约）。
6. A1：B 经局域网用只读帐号读 A，已经通了（2026-10-13）。B 下班有时候关（W54）：Phase 6 之前决定长期放哪里（`docs/architecture.md` 9.4）。
7. 假期：B 已经导入 2026、2027 年（2026-10-13）。2028 年的在 2027 年底前导入、核对回教节日的日期（D61）；诊所临时休息的日子 `admin` 自己加。
8. A8（还没录入 GPiS 的请求要算占用）是 Phase 6 的第一步（6a），建议的做法在 `docs/architecture.md` 11.6。

改空档规则时，`sql/check_available_slots.sql` 和 `backend/app/availability.py` 要一起改，再用上面的测试日期对照一次；提醒名单沿用同一套判断（D41），也要再看一次。
改表结构时：改 `backend/app/db/models.py` → 加 Alembic migration → `pytest`（步骤见 `backend/README.md`「改表结构的步骤」）。
改 API 的回传栏位时：`frontend/src/types.ts` 也要一起改，再 `npm run build`（TypeScript 会指出画面上用到旧栏位的地方）。
