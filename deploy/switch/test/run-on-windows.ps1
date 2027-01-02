# 换机程序（D95）在真的 Windows 上从头跑一次。只给 GitHub Actions 的临时电脑用：会改防火墙、信任证书、建数据库。
# B = C:\Chatbot_Automation（诊所电脑 B 现在装的 f287264），A = C:\A（这个 commit）。全部假资料，没有 GPiS。
$ErrorActionPreference = "Stop"
if (-not $env:GITHUB_ACTIONS) { throw "只在 GitHub Actions 跑" }
$env:SWITCH_NO_PAUSE = "1"
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$switch = Resolve-Path "$PSScriptRoot\.."
$A, $B = "C:\A", "C:\Chatbot_Automation"
$ip = (Get-NetIPConfiguration | Where-Object IPv4DefaultGateway | Select-Object -First 1).IPv4Address[0].IPAddress
$net = $ip.Substring(0, $ip.LastIndexOf("."))
$pcB = if ($ip -eq "$net.250") { "$net.251" } else { "$net.250" }

function Run([string]$file, [string[]]$arguments, [int]$expect = 0, [string]$stdin = "") {
    Write-Host "`n>>> $file $arguments"
    $in = "$env:TEMP\in.txt"; [IO.File]::WriteAllText($in, $stdin)
    $out = cmd.exe /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$switch\files\$file`" $arguments < `"$in`" 2>&1"
    $code = $LASTEXITCODE
    $out | ForEach-Object { Write-Host $_ }
    if ($code -ne $expect) { throw "$file exit $code, expected $expect" }
    return ($out -join "`n")
}
function Check($ok, [string]$what) { if (-not $ok) { throw "FAILED: $what" }; Write-Host "PASS  $what" -ForegroundColor Green }

foreach ($x in @(@($A, "a", "localhost"), @($B, "b", $ip))) {
    $root, $name, $server = $x
    & "$env:PGBIN\createdb.exe" -h localhost -U postgres "switch_$name"; if ($LASTEXITCODE) { throw "createdb" }
    python -m venv --system-site-packages "$root\backend\.venv"; if ($LASTEXITCODE) { throw "venv" }
    $names = if ($name -eq "b") { "REMINDER_CLINIC_NAME=测试诊所`r`nREMINDER_CLINIC_NAME_EN=Test Clinic`r`nREMINDER_BRANCH=Branch`r`n" }
    # B 的 SERVER 是 A 的 IP。这里两台是同一台，所以写 $pcB，不然会被当成 A
    $sql = if ($name -eq "b") { "$pcB\SQLEXPRESS" } else { "localhost\SQLEXPRESS" }
    [IO.File]::WriteAllText("$root\backend\.env", "GPIS_CONNECTION_STRING=DRIVER={X};SERVER=$sql;DATABASE=GPiS;UID=x;PWD=x`r`n" +
        "DATABASE_URL=postgresql+psycopg://postgres:root@localhost:5432/switch_$name`r`nREMINDER_SOURCE=demo`r`n" +
        "WHATSAPP_ALLOWED_RECIPIENTS=60120000001`r`n$names")
    Push-Location "$root\backend"
    $py = ".\.venv\Scripts\python.exe"
    cmd /c "$py -m alembic upgrade head 2>&1" | Select-Object -Last 1; if ($LASTEXITCODE) { throw "alembic" }
    & $py -m app.db.seed | Out-Null
    & $py "$PSScriptRoot\seed.py" . $name; if ($LASTEXITCODE) { throw "seed" }
    Pop-Location
}
# 临时电脑没有人登入桌面：工作排程器用 S4U（诊所用 install-autostart.ps1 建的是 Interactive）
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$A\deploy\start-chatbot.ps1`""
$who = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U -RunLevel Highest
Register-ScheduledTask -TaskName Chatbot_Automation -Action $action -Principal $who | Out-Null

Write-Host "`n===== 1. B read (through the .cmd) ====="
$path = $env:Path       # 有 Windows Terminal 的话 .cmd 会开新视窗，看不到结果：这里先藏起来
$env:Path = ($path -split ";" | Where-Object { $_ -and -not (Test-Path (Join-Path $_ "wt.exe") -ErrorAction SilentlyContinue) -and $_ -notlike "*WindowsApps*" }) -join ";"
$out = (cmd.exe /c "`"$switch\1_PC-B_Read.cmd`"") -join "`n"
$readExit = $LASTEXITCODE; $env:Path = $path
Write-Host $out
Check ($readExit -eq 0 -and $out.Contains($ip) -and $out.Contains("测试诊所") -and $out.Contains("Test Clinic")) "step 1 shows the IP and the names"
Check (-not ($out -match "60123456789")) "no phone numbers on the screen"
Run "b-read.ps1" @("-Root", $A) 1 | Out-Null

Write-Host "`n===== 2. A open ====="
$before = [IO.File]::ReadAllText("$A\backend\.env")
$open = @("-Root", $A, "-Name", "测试诊所", "-NameEn", '"Test Clinic"', "-Branch", "Branch", "-Yes", "-TrustStore", "LocalMachine")
Run "a-open.ps1" ($open + @("-ClientIP", "8.8.8.8")) 1 | Out-Null
Run "a-open.ps1" ($open + @("-ClientIP", $ip)) 1 | Out-Null
Check ([IO.File]::ReadAllText("$A\backend\.env") -eq $before) "wrong IP: .env not changed"
# 防火墙那一步失败：要退回，系统照旧只有自己打得开
Rename-Item "$A\deploy\open-for-pc-b.ps1" x.ps1
Run "a-open.ps1" ($open + @("-ClientIP", $pcB)) 1 | Out-Null
Rename-Item "$A\deploy\x.ps1" open-for-pc-b.ps1
Check ([IO.File]::ReadAllText("$A\backend\.env") -eq $before) "firewall failed: .env is back"
$local = $false
for ($i = 0; $i -lt 30 -and -not $local; $i++) { Start-Sleep 2; try { $local = (Invoke-WebRequest http://127.0.0.1:8000/health -UseBasicParsing).StatusCode -eq 200 } catch { } }
Check $local "firewall failed: A runs on localhost again"

# 弹出视窗按 Cancel 会建的挡住规则：要被清掉
$base = (Get-Content "$A\backend\.venv\pyvenv.cfg" | Where-Object { $_ -match '^home' }) -replace '^home\s*=\s*', ''
New-NetFirewallRule -DisplayName "python.exe" -Direction Inbound -Action Block -Protocol TCP -Program "$base\python.exe" | Out-Null
$out = Run "a-open.ps1" ($open + @("-ClientIP", $pcB))
Check ($out -match "([0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4})") "pair code"
$code = $Matches[1]
Check (-not (Get-NetFirewallRule -DisplayName "python.exe" -ErrorAction SilentlyContinue)) "the block rule is gone"
$rule = Get-NetFirewallRule -DisplayName Chatbot_Automation
Check (($rule | Get-NetFirewallAddressFilter).RemoteAddress -eq $pcB -and ($rule | Get-NetFirewallPortFilter).LocalPort -eq "8000") "firewall: only PC B, port 8000"
$again = Run "a-open.ps1" ($open + @("-ClientIP", $pcB))
Check ($again.Contains($code)) "second run keeps the same certificate"
Check (@(Select-String "$A\backend\.env" -Pattern "^LAN_CLIENTS=").Count -eq 1) ".env has each line once"

Write-Host "`n===== 3. B connect ====="
$connect = @("-Address", $ip, "-TrustStore", "LocalMachine")
$out = Run "b-connect.ps1" ($connect + @("-Code", "0000-0000-0000")) 1
Check ($out.Contains("配对码不一样")) "wrong pair code is refused"
$out = Run "b-connect.ps1" ($connect + @("-Code", $code)) 1 "admin`r`nwrong`r`nadmin`r`nwrong`r`nadmin`r`nwrong`r`n"
Check ($out.Contains("没有登入 A")) "wrong password is refused"
Run "a-open.ps1" ($open + @("-ClientIP", $pcB)) | Out-Null        # 重开：登录次数重新算
$out = Run "b-connect.ps1" ($connect + @("-Code", $code.ToLower())) 0 "admin`r`nFake-pass-123`r`n"
Check (-not ($out -match "60123456789|60198765432|Demo Patient")) "no phone numbers or names on the screen"
Push-Location "$A\backend"; .\.venv\Scripts\python.exe "$PSScriptRoot\seed.py" . check; $ok = $LASTEXITCODE -eq 0; Pop-Location
Check $ok "everything from B is on A"

Write-Host "`n===== Fix ====="
function Get-ServerId { return (Get-NetTCPConnection -LocalPort 8000 -State Listen).OwningProcess }
$id = Get-ServerId
$out = Run "fix.ps1" @("-Root", $A)
Check ($out.Contains("ALL OK") -and (Get-ServerId) -eq $id) "A is fine: nothing is restarted"
$desktop = [Environment]::GetFolderPath("Desktop")
Check ((Test-Path "$desktop\Clinic Admin - Fix.lnk") -and (Test-Path "$env:LOCALAPPDATA\Chatbot\fix\Fix_Clinic-Admin.cmd")) "shortcut on the desktop"
$out = Run "fix.ps1" @("-Address", $ip)
Check ($out.Contains("PC B") -and $out.Contains("ALL OK")) "B is fine"

& "$A\deploy\stop-chatbot.ps1"
$out = Run "fix.ps1" @("-Address", $ip) 1
Check ($out.Contains("连不到 A") -and $out.Contains("打：  $ip")) "A is off: B says what to do on A"
Get-Service postgresql* | Where-Object Status -eq "Running" | Stop-Service -Force
Remove-NetFirewallRule -DisplayName Chatbot_Automation
$out = Run "fix.ps1" @("-Root", $A)
Check (($out -split "修好了").Count -eq 4 -and $out.Contains("ALL OK")) "A: database, system and firewall are repaired"
Check ((Get-NetFirewallRule -DisplayName Chatbot_Automation | Get-NetFirewallAddressFilter).RemoteAddress -eq $pcB) "firewall: only PC B again"

$newB = if ($pcB -eq "$net.250") { "$net.252" } else { "$net.250" }
$out = Run "fix.ps1" @("-Root", $A, "-ClientIP", $newB, "-TrustStore", "LocalMachine")
Check ((Get-NetFirewallRule -DisplayName Chatbot_Automation | Get-NetFirewallAddressFilter).RemoteAddress -eq $newB) "B has a new IP: firewall"
Check (@(Select-String "$A\backend\.env" -Pattern "^LAN_CLIENTS=$newB$").Count -eq 1 -and [IO.File]::ReadAllText("$A\backend\.env").Contains("测试诊所")) "B has a new IP: .env"
# 捷径点的是装好的那一份
$env:Path = ($path -split ";" | Where-Object { $_ -and -not (Test-Path (Join-Path $_ "wt.exe") -ErrorAction SilentlyContinue) -and $_ -notlike "*WindowsApps*" }) -join ";"
$out = (cmd.exe /c "`"$env:LOCALAPPDATA\Chatbot\fix\Fix_Clinic-Admin.cmd`"") -join "`n"
$env:Path = $path
Write-Host $out
Check ($out.Contains("PC B")) "the installed copy runs"

Write-Host "`n===== 4. B stop ====="
# A、B 是同一台，A 占着 port 8000：这里只能走到「旧系统还在跑」，捷径要在诊所看
$out = Run "b-stop.ps1" @("-Address", $ip, "-Yes") 1
Check ($out.Contains("B 打得开 A 的系统")) "B trusts the certificate"
Check (-not (Get-ScheduledTask -TaskName Chatbot_Automation -ErrorAction SilentlyContinue)) "autostart is removed"
& "$A\deploy\stop-chatbot.ps1"
# 没有旧系统、也没有 A：不能停
$out = Run "b-stop.ps1" @("-Address", $ip, "-Yes") 1
Check ($out.Contains("旧系统没有停")) "A is off: the old system is not stopped"
Write-Host "`nALL PASSED" -ForegroundColor Green
exit 0
