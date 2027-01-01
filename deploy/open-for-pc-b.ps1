# 电脑 A：Windows 防火墙只让电脑 B 连到本系统（port 8000）。docs/deploy-pc-a.md 第 5 步，D93。
#
# 用法（系统管理员的 PowerShell）：
#     .\deploy\open-for-pc-b.ps1 -ClientIP 192.168.1.21     只让这个 IP 进来（B 的 IP 改了就再跑一次）
#     .\deploy\open-for-pc-b.ps1 -Remove                    拿掉
#
# 只碰两种规则：自己建的那一条，和 Windows 弹出视窗替本系统的 python.exe 建的（按「允许」会让所有电脑进来，
# 按「取消」会连 B 也挡住）。GPiS、SQL Server 的规则不动。

param([string]$ClientIP, [switch]$Remove)
$ErrorActionPreference = "Stop"
$name = "Chatbot_Automation"

$ip = $null
if (-not $Remove -and ($ClientIP -notmatch '^\d+\.\d+\.\d+\.\d+$' -or -not [Net.IPAddress]::TryParse($ClientIP, [ref]$ip))) {
    throw "要写电脑 B 的 IP，例：-ClientIP 192.168.1.21"
}

Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule

# venv 的 python.exe 会再开真的 python.exe：它的文件夹写在 pyvenv.cfg
$cfg = Get-Content (Join-Path $PSScriptRoot "..\backend\.venv\pyvenv.cfg") -Encoding UTF8 -ErrorAction SilentlyContinue
$pythonHome = ($cfg | Where-Object { $_ -match '^home\s*=' } | Select-Object -First 1) -replace '^home\s*=\s*', ''
if ($pythonHome) {
    $programs = @((Join-Path $pythonHome "python.exe"), (Join-Path $PSScriptRoot "..\backend\.venv\Scripts\python.exe")) |
        ForEach-Object { [IO.Path]::GetFullPath($_) }
    Get-NetFirewallApplicationFilter | Where-Object { $programs -contains [Environment]::ExpandEnvironmentVariables($_.Program) } |
        Get-NetFirewallRule | Where-Object Direction -eq "Inbound" | Remove-NetFirewallRule
}

if ($Remove) {
    Write-Host "Removed. 已经拿掉防火墙规则 $name。"
    exit 0
}
New-NetFirewallRule -DisplayName $name -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8000 `
    -RemoteAddress $ClientIP -Profile Any | Out-Null
Write-Host "Done. 完成：port 8000 只让 $ClientIP 进来。"
