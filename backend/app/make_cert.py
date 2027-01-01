"""做这台电脑（A）的 https 证书（D93）：python -m app.make_cert

- 先在 .env 写 LAN_ADDRESS=<A 的 IP>。证书只对这个 IP 有效；A 的 IP 改了要重做（--replace）。
- cert.pem、chatbot-a.cer：公开的，B 要装 chatbot-a.cer 才不会显示「不安全」。
- key.pem：私钥，只留在 A，不复制、不上传。
- 不能用来签别的证书（CA=false）：B 信任它，只等于信任「A 的这个网址」。
"""

from __future__ import annotations

import argparse
import ipaddress
import sys
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from .serve import cert_dir, lan_address

YEARS = 5


def build(address: str, now: datetime) -> tuple[bytes, bytes, bytes, str]:
    """(cert.pem, key.pem, .cer, 指纹)。"""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Clinic Admin {address}")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=365 * YEARS))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))]), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(key, hashes.SHA256())
    )
    enc = serialization.Encoding
    return (
        cert.public_bytes(enc.PEM),
        key.private_bytes(enc.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()),
        cert.public_bytes(enc.DER),
        cert.fingerprint(hashes.SHA1()).hex().upper(),      # Windows 叫它 Thumbprint（SHA-1，只用来对照）
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.make_cert", description="Make the https certificate")
    parser.add_argument("--replace", action="store_true", help="make a new one (the other PC must install it again)")
    args = parser.parse_args(argv)
    try:
        address = lan_address()
    except RuntimeError as e:
        print(e)
        return 1
    folder = cert_dir()
    if (folder / "key.pem").exists() and not args.replace:
        print(f"{folder} 已经有证书。要重做：--replace（B 要再装一次新的）")
        return 1
    cert, key, cer, thumbprint = build(address, datetime.now(timezone.utc))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "key.pem").write_bytes(key)
    (folder / "cert.pem").write_bytes(cert)
    (folder / "chatbot-a.cer").write_bytes(cer)
    print(f"完成：{folder}")
    print(f"网址：https://{address}:8000")
    print(f"Thumbprint：{thumbprint}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
