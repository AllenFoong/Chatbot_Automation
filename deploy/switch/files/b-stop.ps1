# 第 4 步，电脑 B：停掉 B 的旧系统，桌面放 A 的捷径（D95）。旧的程序和数据库不删，要退回时用。
param([string]$Root = "C:\Chatbot_Automation", [string]$Address, [switch]$Yes, [switch]$Force)
. (Join-Path $PSScriptRoot "common.ps1")
$task = "Chatbot_Automation"

Invoke-Step {
    Title "第 4 步：停掉电脑 B 的旧系统 (PC B)"
    if (-not $Force -and (Test-PcA $Root)) { throw "这台是电脑 A，不能停。第 4 步要在电脑 B 跑。" }
    if (-not $Address) { $Address = Get-GpisHost (Get-EnvLines $Root) }
    if (-not (Test-Ip $Address)) { $Address = (Read-Host "A 的 IP (PC A)").Trim() }

    # A 打不开、或证书还没信任，就不停旧的
    try { Invoke-WebRequest "https://${Address}:8000/health" -UseBasicParsing -TimeoutSec 20 | Out-Null }
    catch { throw "B 现在打不开 https://${Address}:8000，所以旧系统没有停。先做好第 3 步。" }
    Good "B 打得开 A 的系统"

    if (-not $Yes) {
        foreach ($q in "网页没有「不安全」的警告，staff 登入得进去吗？", "Appointments 的数目和 GPiS 一样吗？", "手机打不开这个网址吗？") {
            if ((Read-Host "$q (y/n)") -ne "y") { throw "旧系统没有停，B 继续用旧的。把哪一项不对告诉 Claude。" }
        }
    }
    & (Join-Path $Root "deploy\install-autostart.ps1") -Remove
    if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) { throw "自动启动还在，旧系统没有停干净。" }
    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { throw "旧系统还在跑。" }
    Good "B 的旧系统停了，以后也不会自己启动"

    $shortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "Clinic Admin (PC A).url"
    [IO.File]::WriteAllText($shortcut, "[InternetShortcut]`r`nURL=https://${Address}:8000/`r`n")
    Good "桌面有新的捷径：Clinic Admin (PC A)"
    Write-Host ""
    Write-Host "完成。旧的书签 localhost:8000 可以删掉。员工以后都用桌面的新捷径。" -ForegroundColor Green
}
