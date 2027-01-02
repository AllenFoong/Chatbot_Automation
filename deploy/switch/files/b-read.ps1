# 第 1 步，电脑 B：显示要打进 A 的资料。只读，什么都不改。
param([string]$Root = "C:\Chatbot_Automation", [switch]$Force)
. (Join-Path $PSScriptRoot "common.ps1")

Invoke-Step {
    Title "第 1 步：电脑 B 的资料 (PC B, read only)"
    if (-not $Force -and (Test-PcA $Root)) { throw "这台是电脑 A。第 1 步要在电脑 B 跑。" }
    $server = Get-GpisHost (Get-EnvLines $Root)
    $mine = Get-MyAddresses
    if (Test-Ip $server) { $mine = @($mine | Where-Object { (Get-Network $_) -eq (Get-Network $server) }) }
    if ($mine.Count -eq 0) { throw "B 没有和 A（$server）同一个网络的 IP。" }

    Write-Host ""
    Write-Host "把这 4 样打进电脑 A 的第 2 步（可以用手机拍，没有病人资料）：" -ForegroundColor Green
    Write-Host ""
    Write-Host "  电脑 B 的 IP (PC B)  : $($mine -join '  /  ')"
    & (Get-Python $Root) (Join-Path $PSScriptRoot "b_switch.py") (Join-Path $Root "backend") read
    if ($LASTEXITCODE) { throw "读不到 B 的旧系统。" }
}
