# 电脑 B：信任电脑 A 的 https 证书，打开 https://<A 的 IP>:8000 才不会显示「不安全」（docs/deploy-pc-a.md 第 6 步，D93）。
#
# 用法（员工平常登入的 Windows 帐号，普通的 PowerShell）：
#     .\trust-pc-a.ps1 -Address 192.168.1.20            看 Thumbprint，和 A 画面上的一样才按 y
#     .\trust-pc-a.ps1 -Address 192.168.1.20 -Remove    拿掉
#
# 证书直接从 A 拿，不经网盘。一定要对 Thumbprint：不一样就不是 A。

param([Parameter(Mandatory)][string]$Address, [switch]$Remove)
$ErrorActionPreference = "Stop"

$store = [Security.Cryptography.X509Certificates.X509Store]::new("Root", "CurrentUser")
if ($Remove) {
    $store.Open("ReadWrite")
    $mine = @($store.Certificates | Where-Object Subject -eq "CN=Clinic Admin $Address")
    foreach ($c in $mine) { $store.Remove($c) }
    $store.Close()
    Write-Host "拿掉了 $($mine.Count) 张证书。"
    exit 0
}

$tcp = [Net.Sockets.TcpClient]::new()
if (-not $tcp.ConnectAsync($Address, 8000).Wait(5000)) { throw "连不到 $Address 的 port 8000：A 开着吗？防火墙的 IP 对吗？" }
# 这里先不检查证书（还没信任），只是拿来看；下面由人对 Thumbprint
$accept = [Net.Security.RemoteCertificateValidationCallback] { $true }
$ssl = [Net.Security.SslStream]::new($tcp.GetStream(), $false, $accept)
$ssl.AuthenticateAsClient($Address, $null, [Security.Authentication.SslProtocols]::Tls12, $false)
$cert = [Security.Cryptography.X509Certificates.X509Certificate2]::new($ssl.RemoteCertificate)
$ssl.Dispose(); $tcp.Dispose()

if ($cert.Subject -ne "CN=Clinic Admin $Address") { throw "这不是本系统的证书：$($cert.Subject)" }
Write-Host "Thumbprint: $($cert.Thumbprint)"
if ((Read-Host "Same as on PC A? 和 A 画面上的完全一样吗？(y/n)") -ne "y") {
    Write-Host "Not installed. 没有装。"
    exit 1
}
$store.Open("ReadWrite")      # Windows 会再问一次要不要安装：按 Yes
$store.Add($cert)
$store.Close()
Write-Host "Done. 完成。关掉全部 Edge 视窗再打开 https://${Address}:8000"
