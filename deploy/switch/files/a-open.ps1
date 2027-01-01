# 第 2 步，电脑 A：打进 B 的资料，只给 B 开门（D94、D95）。
# 出错会把 .env 放回原来的样子，A 照旧只有自己打得开。可以重跑（B 的 IP 改了、名字打错）。
# 不碰 GPiS、SQL Server，不重开电脑。
param([string]$Root = "C:\Chatbot_Automation", [string]$ClientIP, [string]$Name, [string]$NameEn, [string]$Branch,
      [switch]$Yes, [string]$TrustStore = "CurrentUser")
. (Join-Path $PSScriptRoot "common.ps1")
$task = "Chatbot_Automation"

function Ask([string]$label, [string]$given, [string]$key, [string[]]$lines) {
    if ($given) { return $given }
    $old = ($lines | Where-Object { $_ -match "^\s*$key\s*=" } | Select-Object -Last 1) -replace "^\s*$key\s*=\s*", ""
    $old = $old.Trim().Trim('"')
    $hint = if ($old) { "（直接按 Enter = $old）" } else { "" }
    while ($true) {
        $answer = (Read-Host "$label$hint").Trim()
        if (-not $answer) { $answer = $old }
        if ($answer -match '["\\$]') { Bad '不能有 " \ $ 这几个符号' } elseif ($answer) { return $answer }
    }
}

function Restart-System { & (Join-Path $Root "deploy\stop-chatbot.ps1"); Start-ScheduledTask -TaskName $task }

function Set-Firewall([string]$ip) {
    $script = Join-Path $Root "deploy\open-for-pc-b.ps1"
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole("Administrators")
    if ($admin) { & $script -ClientIP $ip; return }
    Write-Host "  Windows 会问要不要让 PowerShell 改这台电脑：按 Yes（是）。"
    $p = Start-Process powershell.exe -Verb RunAs -Wait -PassThru -ArgumentList `
        "-NoProfile -ExecutionPolicy Bypass -File `"$script`" -ClientIP $ip"
    if ($p.ExitCode -ne 0) { throw "防火墙没有设好。" }
}

Invoke-Step {
    Title "第 2 步：电脑 A 给电脑 B 开门 (PC A)"
    $lines = Get-EnvLines $Root
    if (-not (Test-PcA $Root)) { throw "这台不是电脑 A（GPiS 的数据库不在这台）。第 2 步要在电脑 A 跑。" }
    if (-not (Test-Path (Join-Path $Root "backend\app\make_cert.py"))) { throw "A 装的版本不能给 B 开门，要先装 chatbot-f287264-pc-a.zip。" }
    if (-not (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue)) { throw "A 还没有设定自动启动（install-autostart.ps1）。" }
    $python = Get-Python $Root

    Write-Host "打进第 1 步在 B 看到的 4 样："
    while ($true) {
        $ip = Ask "  电脑 B 的 IP (PC B)" $ClientIP "LAN_CLIENTS" $lines
        $address = if (Test-Ip $ip) { @(Get-MyAddresses | Where-Object { (Get-Network $_) -eq (Get-Network $ip) }) | Select-Object -First 1 }
        if ($address -and $address -ne $ip) { break }
        $why = if ($address) { "$ip 是 A 自己的 IP，要打 B 的" } else { "$ip 不是和 A 同一个网络的 IP，再看一次 B 的画面" }
        if ($ClientIP) { throw $why }
        Bad $why
    }
    $values = [ordered]@{
        REMINDER_CLINIC_NAME    = Ask "  诊所名字 1 (name)" $Name "REMINDER_CLINIC_NAME" $lines
        REMINDER_CLINIC_NAME_EN = Ask "  诊所名字 2 (name EN)" $NameEn "REMINDER_CLINIC_NAME_EN" $lines
        REMINDER_BRANCH         = Ask "  分行 3 (branch)" $Branch "REMINDER_BRANCH" $lines
        LAN_ADDRESS             = $address
        LAN_CLIENTS             = $ip
    }
    Write-Host ""
    foreach ($k in $values.Keys) { Write-Host "  $k = $($values[$k])" }
    if (-not $Yes -and (Read-Host "都对吗？给 B 开门打 y (y/n)") -ne "y") { throw "没有开门，什么都没改。" }

    # 照原来的行尾、编码以外都不动：只换这 5 行
    $envFile = Join-Path $Root "backend\.env"
    $utf8 = [Text.UTF8Encoding]::new($false)
    $original = [IO.File]::ReadAllBytes($envFile)
    $kept = $lines | Where-Object { $_ -notmatch "^\s*($($values.Keys -join '|'))\s*=" }
    $new = @($kept) + @($values.Keys | ForEach-Object { if ($_ -like "LAN_*") { "$_=$($values[$_])" } else { "$_=`"$($values[$_])`"" } })
    try {
        [IO.File]::WriteAllLines($envFile, [string[]]$new, $utf8)

        # 证书：已经有、IP 也对就用旧的（B 不用再信任一次）
        $dir = if ($env:LAN_CERT_DIR) { $env:LAN_CERT_DIR } else { Join-Path $env:LOCALAPPDATA "Chatbot\cert" }
        $cer = Join-Path $dir "chatbot-a.cer"
        $subject = if (Test-Path $cer) { [Security.Cryptography.X509Certificates.X509Certificate2]::new($cer).Subject }
        if ($subject -ne "CN=Clinic Admin $address") {
            Push-Location (Join-Path $Root "backend")
            try { & $python -m app.make_cert --replace | Out-Host; if ($LASTEXITCODE) { throw "证书没有做好。" } } finally { Pop-Location }
        }
        $expected = [Security.Cryptography.X509Certificates.X509Certificate2]::new($cer)

        Write-Host ""
        Write-Host "  启动中，最多等 3 分钟…… 弹出 Windows 防火墙视窗的话按 Cancel（取消）。"
        Restart-System
        $live = $null
        for ($i = 0; $i -lt 60 -and -not $live; $i++) { Start-Sleep -Seconds 3; try { $live = Get-ServerCertificate $address } catch { } }
        if (-not $live) { throw "系统没有启动。" }
        if ($live.Thumbprint -ne $expected.Thumbprint) { throw "port 8000 回的不是刚做的证书。" }
        Good "系统启动了：https://${address}:8000"

        # 放在启动之后：刚才弹出的视窗建的规则（会把 B 也挡住）也一起清掉
        if (-not $Yes) { Read-Host "  有弹出防火墙视窗的话先按 Cancel，再回来这里按 Enter" | Out-Null }
        Set-Firewall $ip
        $rule = Get-NetFirewallRule -DisplayName $task -ErrorAction SilentlyContinue
        $allowed = @($rule | Get-NetFirewallAddressFilter | ForEach-Object RemoteAddress)
        if ($allowed.Count -ne 1 -or $allowed[0] -ne $ip) { throw "防火墙的规则不对：$($allowed -join ', ')" }
        Good "门开了，只有 $ip 进得来"
    } catch {
        $reason = $_.Exception.Message
        [IO.File]::WriteAllBytes($envFile, $original)
        try { Restart-System } catch { }
        throw "$reason 已经把设定放回原来的样子，A 照旧可以用。"
    }

    # 下面两样没做好也不用退回
    try { Add-TrustedCertificate $expected $TrustStore } catch { Bad "A 自己还没信任证书（B 不受影响）：再跑一次第 2 步，按 Yes" }
    powercfg.exe /change standby-timeout-ac 0
    if ($LASTEXITCODE) { Bad "睡眠要自己设成「永不」：设定、系统、电源" } else { Good "接电源时不会睡眠" }

    Title "完成。到电脑 B 跑第 3 步，要打这个 (go to PC B, step 3)"
    Write-Host ""
    Write-Host "     配对码 (pair code) :  $(Get-PairCode $expected)" -ForegroundColor Green
    Write-Host "     A 的 IP (PC A)     :  $address" -ForegroundColor Green
}
