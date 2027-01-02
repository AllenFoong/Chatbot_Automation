# 换机程序共用的部分（D95）。由 b-read / a-open / b-connect / b-stop 载入。
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
try { [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false) } catch { }

function Title($text) { Write-Host ""; Write-Host "===== $text =====" -ForegroundColor Cyan }
function Good($text) { Write-Host "  [OK] $text" -ForegroundColor Green }
function Bad($text) { Write-Host "  [!!] $text" -ForegroundColor Yellow }

# 每个程序都包在这里：出错时用一句话说，视窗不会自己关掉
function Invoke-Step([scriptblock]$body) {
    $stepExit = 0       # 不能叫 $code：会盖掉各个程序自己的参数（名字不分大小写）
    try { & $body } catch {
        Write-Host ""
        Write-Host "停下来了 (STOPPED)：$($_.Exception.Message)" -ForegroundColor Red
        Write-Host "拍下这个画面给 Claude（上面没有病人资料）。"
        $stepExit = 1
    }
    if (-not $env:SWITCH_NO_PAUSE -and -not $Quiet) { Write-Host ""; Read-Host "按 Enter 关掉 (press Enter to close)" | Out-Null }
    exit $stepExit
}

function Get-EnvLines([string]$root) {
    $file = Join-Path $root "backend\.env"
    if (-not (Test-Path $file)) { throw "找不到 $file：这台电脑没有装本系统？" }
    return [IO.File]::ReadAllLines($file, [Text.UTF8Encoding]::new($false))
}

# GPiS 的 SQL Server 写的是哪一台（只拿地址，不碰密码）
function Get-GpisHost([string[]]$lines) {
    $line = $lines | Where-Object { $_ -match '^\s*GPIS_CONNECTION_STRING\s*=' } | Select-Object -Last 1
    if ($line -match '(?i)SERVER\s*=\s*(?:tcp:)?([^\\,;]+)') { return $Matches[1].Trim() }
    return ""
}

function Get-MyAddresses {
    return @(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
        ForEach-Object IPAddress)
}

# GPiS 的数据库就在这台 = 电脑 A
function Test-PcA([string]$root) {
    $server = Get-GpisHost (Get-EnvLines $root)
    return (@("localhost", ".", "(local)", "127.0.0.1", $env:COMPUTERNAME) + (Get-MyAddresses)) -contains $server
}

function Test-Ip([string]$text) {
    $ip = $null
    return ($text -match '^\d{1,3}(\.\d{1,3}){3}$') -and [Net.IPAddress]::TryParse($text, [ref]$ip)
}

function Get-Network([string]$ip) { return $ip.Substring(0, $ip.LastIndexOf(".")) }

function Get-Python([string]$root) {
    $python = Join-Path $root "backend\.venv\Scripts\python.exe"
    if (-not (Test-Path $python)) { throw "找不到 $python" }
    return $python
}

# 从 A 拿证书。这里还没信任，只是拿来对
function Get-ServerCertificate([string]$address) {
    $tcp = [Net.Sockets.TcpClient]::new()
    try {
        $connected = $false
        try { $connected = $tcp.ConnectAsync($address, 8000).Wait(5000) } catch { }
        if (-not $connected) { return $null }
        $accept = [Net.Security.RemoteCertificateValidationCallback] { $true }
        $ssl = [Net.Security.SslStream]::new($tcp.GetStream(), $false, $accept)
        $ssl.AuthenticateAsClient($address, $null, [Security.Authentication.SslProtocols]::Tls12, $false)
        return [Security.Cryptography.X509Certificates.X509Certificate2]::new($ssl.RemoteCertificate)
    } finally { $tcp.Dispose() }
}

# 配对码 = 证书 Thumbprint 的前 12 个字。A 显示，在 B 打进去：不一样就不是 A
function Get-PairCode($cert) { return ($cert.Thumbprint.Substring(0, 12) -replace '(.{4})(?=.)', '$1-') }

function Add-TrustedCertificate($cert, [string]$location = "CurrentUser") {
    $store = [Security.Cryptography.X509Certificates.X509Store]::new("Root", $location)
    $store.Open("ReadWrite")
    try {
        if (@($store.Certificates | Where-Object Thumbprint -eq $cert.Thumbprint).Count -eq 0) {
            if ($location -eq "CurrentUser") { Write-Host "  Windows 会问要不要安装证书：按 Yes（是）。" }
            $store.Add($cert)
        }
    } finally { $store.Close() }
    Good "这台电脑信任 A 的证书了"
}

# ---------- 电脑 A：启动、防火墙（$Root 是各个程序自己的参数）----------
$task = "Chatbot_Automation"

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

# 等系统启动：回 A 的证书；等不到回 $null
function Wait-System([string]$address) {
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 3
        try { $live = Get-ServerCertificate $address; if ($live) { return $live } } catch { }
    }
    return $null
}
