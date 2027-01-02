# 第 3 步，电脑 B：确认对方真的是 A、信任它的证书、把 B 的设定抄过去、对照名单（D95）。
# B 的旧系统不停、不改。可以重跑。
param([string]$Root = "C:\Chatbot_Automation", [string]$Address, [string]$Code, [switch]$Force,
      [string]$TrustStore = "CurrentUser")
. (Join-Path $PSScriptRoot "common.ps1")

Invoke-Step {
    Title "第 3 步：电脑 B 连到电脑 A (PC B)"
    if (-not $Force -and (Test-PcA $Root)) { throw "这台是电脑 A。第 3 步要在电脑 B 跑。" }
    if (-not $Address) {
        $guess = Get-GpisHost (Get-EnvLines $Root)
        if (-not (Test-Ip $guess)) { $guess = "" }
        $hint = if ($guess) { "（直接按 Enter = $guess）" } else { "" }
        do { $Address = (Read-Host "A 的 IP (PC A)$hint").Trim(); if (-not $Address) { $Address = $guess } } until (Test-Ip $Address)
    }
    $cert = Get-ServerCertificate $Address
    if (-not $cert) { throw "连不到 $Address。第 2 步做完了吗？在 A 打的 B 的 IP 对吗？" }
    for ($i = 0; ; $i++) {
        $typed = if ($Code) { $Code } else { Read-Host "A 画面上的配对码 (pair code)" }
        if (("$typed" -replace '[^0-9A-Fa-f]', '').ToUpper() -eq $cert.Thumbprint.Substring(0, 12)) { break }
        if ($Code -or $i -ge 2) { throw "配对码不一样：对方可能不是 A，没有连。" }
        Bad "不一样，再打一次"
    }
    if ($cert.Subject -ne "CN=Clinic Admin $Address") { throw "这张证书不是 $Address 的。" }
    Good "对方是 A"
    Add-TrustedCertificate $cert $TrustStore

    Title "把 B 的设定抄到 A（画面上只有数目）"
    $pem = Join-Path $env:TEMP "chatbot-pc-a.pem"
    $body = [Convert]::ToBase64String($cert.RawData, "InsertLineBreaks")
    [IO.File]::WriteAllText($pem, "-----BEGIN CERTIFICATE-----`n$body`n-----END CERTIFICATE-----`n")
    try { & (Get-Python $Root) (Join-Path $PSScriptRoot "b_switch.py") (Join-Path $Root "backend") copy $Address $pem; $result = $LASTEXITCODE }
    finally { Remove-Item $pem -ErrorAction SilentlyContinue }
    if ($result -eq 2) { throw "没有登入 A。什么都没抄，可以再跑一次第 3 步。" }
    if ($result -ne 0 -and $result -ne 3) { throw "抄到一半停了。B 的旧系统没有变，可以再跑一次第 3 步。" }

    Title $(if ($result) { "抄好了，但是上面有 [!!] 要先看" } else { "抄好了，两边一样" })
    if (-not $env:SWITCH_NO_PAUSE) {
        Write-Host "关掉全部 Edge 视窗，再按 Enter：会打开 A 的网页。"
        Read-Host | Out-Null
        Start-Process "https://${Address}:8000"
    }
    Write-Host "在网页上检查："
    Write-Host "  1. 没有「不安全」的警告，staff 登入得进去"
    Write-Host "  2. Appointments 的数目和 GPiS 一样"
    Write-Host "  3. 手机连诊所 Wi-Fi 打不开 https://${Address}:8000"
    Write-Host ""
    Write-Host "都对：马上跑第 4 步，中间不要再用旧系统发提醒。" -ForegroundColor Green
    Write-Host "有一项不对：不要跑第 4 步，B 继续用旧系统。" -ForegroundColor Yellow
}
