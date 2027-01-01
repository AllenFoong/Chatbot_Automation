# 电脑 A 当主机，B 用浏览器打开（D94）

本系统装在 **A**，A、B 都用浏览器打开同一个网址。只有一个数据库，所以 B 按过 *Open in WhatsApp*，A 也看得到，不会各记各的。

- **A 要开着、登入 Windows、不睡眠**，B 才打得开。A 关了：B 也不能用，提醒照旧用手机发。
- 对 GPiS 还是**只读**。本系统写的是自己的数据库（登录、提醒记录、NO WA）。
- 没有 AI 回复：这一版不装 webhook，病人的消息不会进来。
- *Open in WhatsApp* 打开的是**手上那台电脑**的 WhatsApp：诊所号码登入在 B，所以在 B 上按。
- 名单不会自己更新：换人、换电脑发提醒之前先按 *Refresh*。

安装包：`chatbot-f287264-pc-a.zip`（B 的 v2 版本 + 开放给 B 的功能，数据库 `0008`）。SHA256 前 8 个字：`D392C83B`。

**先做完 B 的 v2 更新**（[`pc-b-appointments-update.md`](pc-b-appointments-update.md)），名单、数目和 GPiS 对得上，才做这一份。

> A 装好之后（第 4 步），第 1、5、6、7 步里 B 连到 A 的部分可以用换机程序 [`deploy/switch/`](../deploy/switch/)（D95）：连点 4 个档案，不用贴指令。

## 0. 可以做吗（只看，不改任何东西）

A 是 GPiS 的主机：A 出问题，两台都用不了 GPiS。以前定了 A 上什么都不装（规则 1、W52），所以**先得到诊所同意**，要说清楚：

> A 会多装 3 样东西（Python、PostgreSQL、本系统），对 GPiS 只读。A 要一直开着、登入 Windows。安装在下班后做，可能要重开 A 一次。不满意可以全部移除。

在 A 开 Windows PowerShell，整段贴上（只显示，不改东西）。GPiS 照平常开着：

```powershell
$os = Get-CimInstance Win32_OperatingSystem
"Windows : $($os.Caption) $($os.Version) $($os.OSArchitecture)"
"Memory  : total {0:N1} GB, free {1:N1} GB" -f ($os.TotalVisibleMemorySize/1MB), ($os.FreePhysicalMemory/1MB)
"Disk C  : free {0:N0} GB" -f ((Get-PSDrive C).Free/1GB)
"Ports   : $((Get-NetTCPConnection -State Listen -LocalPort 8000,5432 -ErrorAction SilentlyContinue).LocalPort -join ',')"
"Native  : $([bool](Get-OdbcDriver -Name 'SQL Server Native Client 11.0' -Platform '64-bit' -ErrorAction SilentlyContinue))"
"Postgres: $(Test-Path 'C:\Program Files\PostgreSQL')"
"Python  : $(Test-Path "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe")"
Get-NetIPConfiguration | Where-Object IPv4DefaultGateway | ForEach-Object { "IP      : $($_.IPv4Address.IPAddress)" }
```

| | 可以 | 停，不要装 |
|---|---|---|
| Windows | 10 或 11，64 位 | 7、8、32 位、Server |
| Memory | total 8 GB 以上，free 2 GB 以上 | 少于这个 |
| Disk C | free 10 GB 以上 | 少于这个 |
| Ports | 空的 | 有 `8000` 或 `5432` |

`Native` 要是 `True`：A 的 SQL Server 2012 本来就带着 *SQL Server Native Client 11.0*，用它读 GPiS，**不用装 ODBC Driver 18**（它的安装程序会要求重开电脑）。`Postgres`、`Python` 本来是 `True` 的记下来：那是别的程序在用的，以后移除时不要删。`Postgres` 是 `True` 的话先停下来问。

同时记下 B 的 IP（在 B 跑最后一行）。A、B 的 IP 要固定：请管网络的人在 router 保留（*DHCP reservation*）。IP 不写进仓库、不截图。

## 1. 从 B 抄下来（在 B）

病人的资料不经档案、网盘、USB。看 B 有几个 NO WA 号码：

```powershell
$psql = (Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe")[0].FullName
& $psql -h localhost -U chatbot -d chatbot -w -c "SELECT wa_phone FROM wa_contacts WHERE reminders_opt_out_at IS NOT NULL;"
```

- 0 个：不用抄。30 个以内：第 4 步看着这个画面打进 A。更多的话先问开发者。**不要拍照、不要抄在纸上留着。**
- B 的 *Settings* 里自己加过的休息日、医生请假，*Reminders* 的 *Extra note*：也在第 4 步看着打一次。
- 以前发过的提醒记录不搬。所以**当天的提醒全部发完**才换。

## 2. 在 A 装程序（下班后，没有人用 GPiS）

先确认 GPiS 有最近的备份。下载、看数位签章、安装的选项都和 B 一样：[`deploy-pc-b.md`](deploy-pc-b.md) 第 3 节第 1–4 步（数据库、帐号也叫 `chatbot`，A 用自己的密码）。A 不同的地方：

- Python **不勾** *Add python.exe to PATH*。`deploy-pc-b.md` 第 3 节第 2 步的 ODBC Driver 18 跳过。
- 安装程序说要重开电脑：先关好 GPiS 再重开，然后**先确认 A、B 的 GPiS 都能用**，再继续。
- 不动 SQL Server、GPiS 的任何设定，也**不要**再跑 `create_readonly_login.sql`：`chatbot_reader` 已经有了。

让 PostgreSQL 少用内存、只听 A 自己。打开 *SQL Shell (psql)*，用 `postgres` 登入：

```sql
ALTER SYSTEM SET listen_addresses = 'localhost';
ALTER SYSTEM SET shared_buffers = '64MB';
ALTER SYSTEM SET max_connections = 25;
\q
```

系统管理员的 PowerShell（只重开 PostgreSQL，不是 SQL Server）：

```powershell
Restart-Service postgresql-x64-18
Get-Service postgresql-x64-18, 'MSSQL$SQLEXPRESS'
```

两个都要是 `Running`。

## 3. 放本系统（普通的 PowerShell）

zip 经 Google Drive 链接在 InPrivate 视窗下载，不登入帐号（D64）。

```powershell
(Get-FileHash "$HOME\Downloads\chatbot-f287264-pc-a.zip").Hash.Substring(0,8)
Test-Path C:\Chatbot_Automation
```

要看到 `D392C83B` 和 `False`。

第一行让这个帐号可以跑本系统的脚本（问的话按 `Y`）。画面上中文变成 `?` 没关系，看英文和数字。

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
Expand-Archive "$HOME\Downloads\chatbot-f287264-pc-a.zip" C:\Chatbot_Automation
Get-Content C:\Chatbot_Automation\VERSION.txt
Get-ChildItem C:\Chatbot_Automation -Recurse -File | Unblock-File
cd C:\Chatbot_Automation\backend
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
notepad .env
```

`VERSION.txt` 要有 `PC A`，pip 最后是 `Successfully installed …`。

记事本问要不要建新档，按是。内容（`<…>` 换成自己的；`chatbot_reader` 的密码、诊所名字和 B 的 `.env` 一样）：

```ini
GPIS_CONNECTION_STRING=DRIVER={SQL Server Native Client 11.0};SERVER=localhost\SQLEXPRESS;DATABASE=GPiS;UID=chatbot_reader;PWD=<密码>;TrustServerCertificate=yes;ApplicationIntent=ReadOnly
GPIS_EXPECTED_DATABASE=GPiS
DATABASE_URL=postgresql+psycopg://chatbot:<A 的 chatbot 密码>@localhost:5432/chatbot
AI_REPLIES_ENABLED=false
REMINDER_CLINIC_NAME=<和 B 一样>
REMINDER_CLINIC_NAME_EN=<和 B 一样>
REMINDER_BRANCH=<和 B 一样>
LAN_ADDRESS=<A 的 IP>
LAN_CLIENTS=<B 的 IP>
```

## 4. 建表、帐号、设定

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\python.exe -m app.db.create_staff admin "Admin" --admin
.\.venv\Scripts\python.exe -m app.db.create_staff staff "Staff"
.\.venv\Scripts\python.exe -m app.reminders_cli --check-gpis
.\.venv\Scripts\python.exe -m app.make_cert
```

要看到 `0008 (head)`、`--check-gpis` 两个 `[OK]`，最后印出网址和 **Thumbprint**（第 6 步要对，视窗留着）。

B 有 NO WA 号码的话，看着 B 的画面一个一个打：

```powershell
.\.venv\Scripts\python.exe -m app.no_wa admin
```

最后显示的数目要和 B 一样。

## 5. 防火墙、自动启动

**系统管理员的** PowerShell，防火墙只让 B 进来：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
C:\Chatbot_Automation\deploy\open-for-pc-b.ps1 -ClientIP <B 的 IP>
```

**普通的** PowerShell：

```powershell
C:\Chatbot_Automation\deploy\install-autostart.ps1
Start-ScheduledTask -TaskName Chatbot_Automation
```

Windows 弹出防火墙视窗的话按 **Cancel**，再跑一次上面的 `open-for-pc-b.ps1`（按「允许」会让所有电脑进来，按「取消」会把 B 也挡住，脚本会拿掉这两种规则）。

*设定 → 系统 → 电源与睡眠*：接电源时**永不**睡眠。

## 6. 信任证书、打开

A 的连线是加密的，证书是自己做的，所以两台电脑都要先装一次。**在 A**：

```powershell
C:\Chatbot_Automation\deploy\trust-pc-a.ps1 -Address <A 的 IP>
```

**在 B**：同一个 zip 下载、对 hash，只拿里面的脚本：

```powershell
Expand-Archive "$HOME\Downloads\chatbot-f287264-pc-a.zip" "$HOME\Downloads\pc-a"
Unblock-File "$HOME\Downloads\pc-a\deploy\trust-pc-a.ps1"
& "$HOME\Downloads\pc-a\deploy\trust-pc-a.ps1" -Address <A 的 IP>
```

Thumbprint 和第 4 步的**完全一样**才按 `y`，Windows 再问一次按 *Yes*。关掉全部 Edge 视窗再打开。

两台都打开 `https://<A 的 IP>:8000`，检查：

1. 网址旁边没有「不安全」，登录得进去。有警告就**停**，不要按「继续前往」。
2. `admin` → *Settings → Clinic closures*：导入 2027 年的公共假期；照 B 加上自己加过的休息日、医生请假；*Extra note* 照 B 打。*Slots & auto-confirm* 的自动确认是 Off。
3. *Reminders*、*Appointments*：数目和 B 旧的系统、GPiS 一样。
4. 用手机连诊所的 Wi-Fi 打开同一个网址：**要打不开**。
5. A、B 的 GPiS 照平常用，速度没有变慢。A 的工作管理员看内存，free 还有 1 GB 以上。
6. 重开 A、登入 Windows，等 1 分钟，B 还是打得开。

第 5 项不对：在 A 跑 `C:\Chatbot_Automation\deploy\stop-chatbot.ps1`，再照第 8 步移除。

## 7. 停掉 B 自己的系统

上面全部对了才做。**一定要做**：不然有两本记录，病人可能收到两次提醒。在 B：

```powershell
C:\Chatbot_Automation\deploy\install-autostart.ps1 -Remove
Remove-Item "$HOME\Downloads\pc-a" -Recurse -Force
```

B 的书签、桌面捷径换成 `https://<A 的 IP>:8000`，旧的 `http://localhost:8000` 删掉。两台「下载」里的 zip、Google Drive 的档案都删掉。

B 的程序和数据库先留两个星期，可以退回。两个星期后没问题：B 上删 `C:\Chatbot_Automation`、`%LOCALAPPDATA%\Chatbot`、数据库 `chatbot`（里面都有病人资料）。

## 8. 退回 / 从 A 移除

**退回 B**：先在 A 跑 `C:\Chatbot_Automation\deploy\install-autostart.ps1 -Remove`，再在 B：

```powershell
C:\Chatbot_Automation\deploy\install-autostart.ps1
Start-ScheduledTask -TaskName Chatbot_Automation
```

B 用回 `http://localhost:8000`。在 A 新加的 NO WA 要在 B 再按一次；当天已经在 A 发过的，B 不知道。

**从 A 全部移除**（下班后）：

1. 系统管理员的 PowerShell：`Set-ExecutionPolicy -Scope Process Bypass`，再跑 `C:\Chatbot_Automation\deploy\open-for-pc-b.ps1 -Remove`。
2. 普通的 PowerShell（A、B 的 `trust-pc-a.ps1 -Address <A 的 IP> -Remove` 也各跑一次）：
   ```powershell
   C:\Chatbot_Automation\deploy\trust-pc-a.ps1 -Address <A 的 IP> -Remove
   C:\Chatbot_Automation\deploy\install-autostart.ps1 -Remove
   cd C:\
   Remove-Item C:\Chatbot_Automation, "$env:LOCALAPPDATA\Chatbot", "$env:APPDATA\postgresql" -Recurse -Force
   ```
3. *设定 → 应用*：移除 PostgreSQL 18、Python 3.11.9。第 0 步本来就有的**不要删**。
4. 删掉 `C:\Program Files\PostgreSQL`（里面的 `data` 有病人资料，移除程序不会自己删）。
5. **不要**删 SQL Server 的任何东西。`chatbot_reader` 也留着，B 退回时要用。
6. 确认 A、B 的 GPiS 都能用。

## 9. 改了什么要再做什么

| 改了 | 要做 |
|---|---|
| B 的 IP | A 的 `.env` 改 `LAN_CLIENTS`，重跑 `open-for-pc-b.ps1`，`stop-chatbot.ps1` 再 `Start-ScheduledTask` |
| A 的 IP | `.env` 改 `LAN_ADDRESS`，`python -m app.make_cert --replace`，重开本系统，A、B 重跑 `trust-pc-a.ps1` |
| B 突然打不开 | A 开着吗、登入了吗？看 A 的 `%LOCALAPPDATA%\Chatbot\logs\start.log` 和最新的 `uvicorn-*.log` |
| 证书 5 年后到期（2032 年初） | 和 A 的 IP 改了一样做 |

## 10. 安装记录

### 第一晚（2027-01-02 凌晨，远程连 A，诊所已经同意）

- A：Windows 11 Pro for Workstations 64 位、内存 190.7 GB（空 159.1）、`C:` 空 21 GB，port 8000、5432 空着。
- GPiS 的备份：诊所用 SQLBackupAndFTP 存到另一个硬盘，看来只有员工按 *Run Now* 才有（5 PM 的排程没看到结果）。装之前补了一个，大约 83 MB，和之前的一样大。
- ODBC Driver 18 没有装：重开电脑的话远程会断。改用 A 本来就有的 *SQL Server Native Client 11.0*，`--check-gpis` 两个 `[OK]`。
- `alembic` 一开始失败：`.env` 里 `chatbot` 的密码和 PostgreSQL 的不一样，之后改好了。`chatbot_reader` 的密码也错过一次：它有 Windows 的密码规则，错太多次可能会锁住，B 也会读不到，不要一直重试。
- 2027 年的假期导入了，*Appointments* 读的是 *GPiS*，A 的 GPiS 照常能用。
- 先不写 `LAN_CLIENTS`，只有 A 自己打得开。B 还没换过去；*Appointments* 的数目还没和 GPiS 对。
