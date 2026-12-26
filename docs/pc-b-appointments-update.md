# 电脑 B：加上预约页面（Appointments）

安装包：`chatbot-f287264-appointments-v2.zip`。这是 B 现在的版本（`f287264`）**只加预约页面 + 天蓝色新外观**（D86、D88）：没有 AI 改动、不改数据库、不改 `.env`。整个系统从青绿色变成天蓝色，先跟员工说一声。
旧的安装包（没有 `-v2`）不要再用。
SHA256 前 8 个字：`21474E57`。

**全部在 Windows PowerShell 里做**（每一行前面有 `PS`，不是 Command Prompt）。一段一段贴，结果和写的不一样就**停下来**，不要做下一段。
等当天的提醒发完再做：中间系统会停大约 10 分钟。

## 1. 下载，对 hash

把 zip 放到 B 的 *Downloads*（B 上不登入自己的帐号的话，经 Google Drive 链接在 InPrivate 视窗下载，用完删掉）。

```powershell
(Get-FileHash "$HOME\Downloads\chatbot-f287264-appointments-v2.zip").Hash.Substring(0,8)
```

要看到 `21474E57`。

## 2. 停下来，旧的改名留着

先关掉开着 `C:\Chatbot_Automation` 的视窗。

```powershell
C:\Chatbot_Automation\deploy\stop-chatbot.ps1
cd C:\
Get-Content C:\Chatbot_Automation\VERSION.txt
Test-Path C:\Chatbot_Automation.old
```

要看到 `已经停了`、`commit f287264`、`False`。版本不是 `f287264` 就停下来。

（只有装过没有 `-v2` 的那一包，最后才会是 `True`：先确认现在的系统正常，再跑 `Remove-Item C:\Chatbot_Automation.old -Recurse -Force`，`Test-Path` 再看一次要是 `False`。）

```powershell
Rename-Item C:\Chatbot_Automation Chatbot_Automation.old
Test-Path C:\Chatbot_Automation
```

要看到 `False`。`Access denied`：工作管理员 → *Windows Explorer* 右键 → *Restart*，再改名一次。

## 3. 放新的

```powershell
Expand-Archive "$HOME\Downloads\chatbot-f287264-appointments-v2.zip" C:\Chatbot_Automation
Get-Content C:\Chatbot_Automation\VERSION.txt
Get-ChildItem C:\Chatbot_Automation -Recurse -File | Unblock-File
Copy-Item C:\Chatbot_Automation.old\backend\.env C:\Chatbot_Automation\backend\.env
```

`VERSION.txt` 要有 `Appointments page only, v2`。

```powershell
cd C:\Chatbot_Automation\backend
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

要看到 `Successfully installed …`。

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.reminders_cli --check-gpis
```

要看到 `0008 (head)` 和两个 `[OK]`。**不用跑** `alembic upgrade`。

## 4. 启动，检查

```powershell
cd C:\
Start-ScheduledTask -TaskName Chatbot_Automation
```

等 1 分钟（启动时会先自动备份），打开 <http://localhost:8000>，按 `Ctrl+F5`：

1. *Reminders*：明天的名单照旧。
2. *Appointments*：右上角写 *GPiS*；背景的扫描线动大约 10 秒后停下。画面卡的话告诉开发者。
3. 选同一天，*All* 的数目减掉 *Waiting for clinic*，要和 GPiS 那一天全部预约的数目一样（GPiS 那边先拿掉 Status 的筛选）。再对 *Confirmed*。
4. 挑 3 行看时间、医生、Remarks 对不对。

对不上的话只记日期、时间、医生，**不要截图**（有真的病人资料）。

## 5. 要退回旧版

随时可以：数据库没有改，不用还原备份。

```powershell
C:\Chatbot_Automation\deploy\stop-chatbot.ps1
cd C:\
Rename-Item C:\Chatbot_Automation Chatbot_Automation.new
Rename-Item C:\Chatbot_Automation.old Chatbot_Automation
Start-ScheduledTask -TaskName Chatbot_Automation
```

## 6. 用了一两天没问题

删掉旧的和 zip（旧的里面有 `.env` 的密码）：

```powershell
Remove-Item C:\Chatbot_Automation.old -Recurse -Force
Remove-Item "$HOME\Downloads\chatbot-f287264-appointments-v2.zip"
```
