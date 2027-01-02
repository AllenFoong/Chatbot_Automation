# 「打不开就点这个」（D96）：电脑 A、B 用同一个，自己分辨是哪一台，找出哪里坏了，能修的自己修。
# 不改 GPiS、SQL Server，不重开电脑，不删资料。系统好好的时候点了也没关系：不会重开。
param([string]$Root = "C:\Chatbot_Automation", [string]$Address, [string]$ClientIP, [string]$TrustStore = "CurrentUser")
. (Join-Path $PSScriptRoot "common.ps1")
$script:todo = @()
function Todo($text) { Bad $text; $script:todo += $text }

# 第一次：放一份在这台电脑，桌面建捷径。之后只点捷径
function Install-Shortcut {
    $home2 = Join-Path $env:LOCALAPPDATA "Chatbot\fix"
    if ($PSScriptRoot -like "$home2*") { return }
    New-Item -ItemType Directory -Force (Join-Path $home2 "files") | Out-Null
    Copy-Item (Join-Path $PSScriptRoot "*") (Join-Path $home2 "files") -Force
    Copy-Item (Join-Path $PSScriptRoot "..\Fix_Clinic-Admin.cmd") $home2 -Force
    Get-ChildItem $home2 -Recurse -File | Unblock-File
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Clinic Admin - Fix.lnk"))
    $link.TargetPath = Join-Path $home2 "Fix_Clinic-Admin.cmd"
    $link.IconLocation = "$env:SystemRoot\System32\shell32.dll,23"
    $link.Save()
    Good "桌面有捷径了：Clinic Admin - Fix。下次打不开就点它"
}

function Get-EnvValue([string[]]$lines, [string]$key) {
    $line = $lines | Where-Object { $_ -match "^\s*$key\s*=" } | Select-Object -Last 1
    return ("$line" -replace "^\s*$key\s*=\s*", "").Trim().Trim('"')
}

# 200 = 好；403 = 系统说这台电脑不在名单；其他文字 = 错误
function Get-Health([string]$url) {
    try { return [string][int](Invoke-WebRequest "$url/health" -UseBasicParsing -TimeoutSec 20).StatusCode }
    catch { if ($_.Exception.Response) { return [string][int]$_.Exception.Response.StatusCode }; return $_.Exception.Message }
}

function Repair-A {
    Title "这台是电脑 A（主机）：检查中 (PC A)"
    $lines = Get-EnvLines $Root
    $lan, $clients = (Get-EnvValue $lines "LAN_ADDRESS"), (Get-EnvValue $lines "LAN_CLIENTS")

    # 1. GPiS 的数据库：只看，不动
    $sql = Get-Service 'MSSQL$SQLEXPRESS' -ErrorAction SilentlyContinue
    if ($sql -and $sql.Status -ne "Running") { Todo "GPiS 的数据库没有在跑：GPiS 也打不开。这个不能自己修，找 GPiS 的人" }

    # 2. 本系统的数据库
    $pg = Get-Service "postgresql*" -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
    if (-not $pg) { Todo "找不到 PostgreSQL" }
    elseif ($pg.Status -eq "Running") { Good "系统的数据库在跑" }
    else {
        Write-Host "  系统的数据库停了，正在启动。Windows 问要不要改这台电脑的话按 Yes。"
        try {
            if (([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole("Administrators")) { Start-Service $pg.Name }
            else { Start-Process powershell.exe -Verb RunAs -Wait -ArgumentList "-NoProfile -Command Start-Service '$($pg.Name)'" }
        } catch { }
        if ((Get-Service $pg.Name).Status -eq "Running") { Good "系统的数据库启动了（修好了）" } else { Todo "系统的数据库启动不了" }
    }

    # 3. A 的 IP
    if ($lan -and (Get-MyAddresses) -notcontains $lan) {
        Todo "A 的 IP 变了（以前 $lan，现在 $((Get-MyAddresses) -join ' / ')），或者网络线没有接好。先看网络；真的变了就告诉 Claude，B 的 GPiS 也要改"
        return
    }

    # 4. 系统有没有回应。没有才重开
    $url = if ($clients) { "https://${lan}:8000" } else { "http://127.0.0.1:8000" }
    function Test-Up { if ($clients) { try { return [bool](Get-ServerCertificate $lan) } catch { return $false } } else { return (Get-Health $url) -eq "200" } }
    if (Test-Up) { Good "系统在跑" }
    else {
        if (-not (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue)) { Todo "自动启动不见了（工作排程器没有 $task）"; return }
        Write-Host "  系统没有在跑，正在重新启动，最多等 3 分钟……"
        Restart-System
        for ($i = 0; $i -lt 60 -and -not (Test-Up); $i++) { Start-Sleep -Seconds 3 }
        if (Test-Up) { Good "系统启动了（修好了）" }
        else {
            Todo "系统启动不了"
            $log = Join-Path $env:LOCALAPPDATA "Chatbot\logs\start.log"
            if (Test-Path $log) { Write-Host "  最后的记录："; Get-Content $log -Tail 6 -Encoding UTF8 | ForEach-Object { Write-Host "    $_" } }
            return
        }
    }

    # 5. 读不读得到 GPiS（只读，试一次）
    Push-Location (Join-Path $Root "backend")
    try {
        $ErrorActionPreference = "Continue"       # Windows PowerShell 5.1：python 写 stderr 不算出错
        & (Get-Python $Root) -m app.reminders_cli --check-gpis *> $null
        $gpis = $LASTEXITCODE
    } finally { Pop-Location; $ErrorActionPreference = "Stop" }
    if ($gpis -eq 0) { Good "读得到 GPiS" } else { Todo "系统读不到 GPiS。先看 GPiS 自己打不打得开" }

    # 6. 给 B 的门
    if (-not $clients) { Todo "还没有给 B 开门：跑换机程序的第 2 步"; return }
    $rule = Get-NetFirewallRule -DisplayName $task -ErrorAction SilentlyContinue
    $allowed = if ($rule) { @($rule | Get-NetFirewallAddressFilter | ForEach-Object RemoteAddress) } else { @() }
    if (@($allowed).Count -eq 1 -and @($allowed)[0] -eq $clients -and $rule.Enabled -eq "True") { Good "门只开给 $clients" }
    else {
        try { Set-Firewall $clients; Good "防火墙重新设好了（修好了）" } catch { Todo "防火墙没有设好：再跑一次，Windows 问的时候按 Yes" }
    }

    # 7. B 的 IP 变了
    if ($ClientIP) { $new = $ClientIP }
    elseif ($env:SWITCH_NO_PAUSE) { $new = "" }
    else { Write-Host ""; $new = (Read-Host "B 的画面有叫你打新的 IP 吗？有就打进来，没有直接按 Enter").Trim() }
    if ($new -and $new -ne $clients) {
        & (Join-Path $PSScriptRoot "a-open.ps1") -Root $Root -ClientIP $new -Yes -Quiet -TrustStore $TrustStore -Name (Get-EnvValue $lines "REMINDER_CLINIC_NAME") `
            -NameEn (Get-EnvValue $lines "REMINDER_CLINIC_NAME_EN") -Branch (Get-EnvValue $lines "REMINDER_BRANCH")
        if ($LASTEXITCODE) { Todo "没有改成新的 IP（看上面的原因）" } else { Good "门改开给 $new（修好了），回 B 再打开一次" }
    }
    $script:open = $url
}

function Repair-B {
    Title "这台是电脑 B：检查中 (PC B)"
    $envFile = Join-Path $Root "backend\.env"
    if (-not $Address) {
        $link = Join-Path ([Environment]::GetFolderPath("Desktop")) "Clinic Admin (PC A).url"
        if ((Test-Path $link) -and ((Get-Content $link -Raw) -match 'https://([\d.]+):8000')) { $Address = $Matches[1] }
        elseif (Test-Path $envFile) { $Address = Get-GpisHost (Get-EnvLines $Root) }
    }
    while (-not (Test-Ip $Address)) { $Address = (Read-Host "A 的 IP (PC A)").Trim() }

    # 1. 网络
    $mine = @(Get-MyAddresses | Where-Object { (Get-Network $_) -eq (Get-Network $Address) })
    if ($mine.Count -eq 0) { Todo "B 没有连上诊所的网络：看网络线 / Wi-Fi，连好了再点一次"; return }
    Good "B 有连上诊所的网络，IP 是 $($mine -join ' / ')"

    # 2. 连不连得到 A
    $cert = $null
    try { $cert = Get-ServerCertificate $Address } catch { }
    if (-not $cert) {
        Todo "B 连不到 A 的系统"
        Write-Host ""
        Write-Host "  到电脑 A：" -ForegroundColor Yellow
        Write-Host "    1. 看 A 有没有开着、登入 Windows"
        Write-Host "    2. 在 A 点同一个捷径 Clinic Admin - Fix"
        Write-Host "    3. 它问 B 的新 IP 时，打：  $($mine[0])" -ForegroundColor Green
        return
    }
    Good "连得到 A"

    # 3. 证书、名单
    $health = Get-Health "https://${Address}:8000"
    if ($health -eq "403") {
        Todo "B 的 IP 变了，A 不让它进"
        Write-Host "  在 A 点同一个捷径 Clinic Admin - Fix，问 B 的新 IP 时打：  $($mine[0])" -ForegroundColor Green
        return
    }
    if ($health -ne "200") {
        $trusted = @(Get-ChildItem Cert:\CurrentUser\Root | Where-Object Thumbprint -eq $cert.Thumbprint).Count -gt 0
        if ($trusted) { Todo "A 有回应，但是打不开：$health。先在 A 点同一个捷径" }
        else { Todo "B 不认得 A 的证书。不要按「继续前往」：在 A 跑换机程序第 2 步，再在 B 跑第 3 步" }
        return
    }
    Good "A 的系统打得开"
    $script:open = "https://${Address}:8000"
}

Invoke-Step {
    $script:open = ""
    try { Install-Shortcut } catch { Bad "桌面捷径没有做好，不影响检查" }
    if ((Test-Path (Join-Path $Root "backend\.env")) -and (Test-PcA $Root)) { Repair-A } else { Repair-B }

    if ($script:todo.Count) {
        Title "还没好 (NOT FIXED)"
        $script:todo | ForEach-Object { Write-Host "  - $_" -ForegroundColor Yellow }
        Write-Host ""
        Write-Host "照上面的做，再点一次。"
        Write-Host "修好之前：看 GPiS，用手机发提醒，记下发过哪些。"
        throw "还有 $($script:todo.Count) 样没好。"
    }
    Title "全部正常 (ALL OK)"
    Write-Host "  网址：$($script:open)"
    Write-Host "  网页还是打不开：关掉全部 Edge 视窗再开。"
    if (-not $env:SWITCH_NO_PAUSE) { Start-Process $script:open }
}
