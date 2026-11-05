"""같은 와이파이의 팀원이 각자 노트북으로 리허설·독립 채점을 하도록 HTTPS로 서버를 띄운다.

방식 출처: gesture-script-demo(Cue)의 팀 테스트 모드(scripts/start-lan.mjs, LAN-TEST.md).
- 이 컴퓨터의 사설 IP 한 곳의 8443 포트에서만 연다.
- 카메라·마이크는 HTTPS에서만 되므로 프로젝트 전용 테스트 CA를 만들어 서버 인증서에 서명한다.
  팀원은 lan-share/의 CA 인증서를 자기 기기에 한 번 등록한다 (등록 방법: Cue의 LAN-TEST.md와 같음).
- 접속 암호는 실행할 때마다 새로 만든다. 개인 키(.lan/)는 공유하지 않는다.
- 기존 8000번 서버는 먼저 끈다 (두 서버가 같은 분석 작업을 이어 받지 않게).

실행: .venv/bin/python tools/serve_lan.py   [--host 192.168.0.10]
"""
import argparse
import ipaddress
import os
import secrets
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAN = ROOT / ".lan"
SHARE = ROOT / "lan-share"
PORT = 8443


def private_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # 패킷은 나가지 않고, 나갈 때 쓸 내 주소만 알아낸다
        return s.getsockname()[0]
    finally:
        s.close()


def ssl(*args):
    subprocess.run(["openssl", *args], check=True, capture_output=True)


def certs(ip):
    LAN.mkdir(mode=0o700, exist_ok=True)
    ca_key, ca = LAN / "ca.key", LAN / "ca.crt"
    if not ca.exists():
        ssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "90", "-keyout", ca_key, "-out", ca,
            "-subj", "/CN=Presentation Coach Test CA")
    key, csr, crt, ext = LAN / "server.key", LAN / "server.csr", LAN / "server.crt", LAN / "server.ext"
    ext.write_text(f"basicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\n"
                   f"extendedKeyUsage=serverAuth\nsubjectAltName=IP:{ip},DNS:localhost\n")
    ssl("req", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", csr, "-subj", f"/CN={ip}")
    ssl("x509", "-req", "-in", csr, "-CA", ca, "-CAkey", ca_key, "-CAcreateserial", "-days", "30",
        "-out", crt, "-extfile", ext)
    for p in (ca_key, key):
        p.chmod(0o600)
    SHARE.mkdir(exist_ok=True)
    (SHARE / "Coach-Test-CA.crt").write_bytes(ca.read_bytes())
    fp = subprocess.run(["openssl", "x509", "-in", ca, "-noout", "-fingerprint", "-sha256"],
                        capture_output=True, text=True).stdout.strip()
    (SHARE / "인증서-지문.txt").write_text(fp + "\n")
    return key, crt, fp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.environ.get("LAN_HOST"))
    a = ap.parse_args()
    ip = a.host or private_ip()
    if not ipaddress.ip_address(ip).is_private:
        sys.exit(f"{ip}는 사설 IP가 아닙니다. --host로 이 컴퓨터의 사설 IP를 지정하세요.")
    key, crt, fp = certs(ip)
    password = secrets.token_urlsafe(9)
    url = f"https://{ip}:{PORT}"
    (LAN / "접속정보.txt").write_text(f"주소: {url}\n암호: {password}\n")
    (SHARE / "URL.txt").write_text(url + "\n")
    print(f"\n  주소  {url}\n  암호  {password}   (재시작하면 바뀜)\n  팀원에게 줄 것: 주소·암호, lan-share/Coach-Test-CA.crt, 지문 {fp}\n"
          "  인증서 등록 방법: gesture-script-demo/LAN-TEST.md의 '팀원 최초 인증서 등록'\n"
          "  ⚠ 팀원의 영상·음성은 분석을 위해 이 컴퓨터(data/sessions)에 저장됩니다. 종료: Ctrl+C\n")
    env = {**os.environ, "LAN_PASSWORD": password, "LAN_HOSTS": f"{ip},localhost"}
    sys.stdout.flush()  # exec 전에 안내문을 내보낸다
    os.chdir(ROOT)
    os.execvpe(sys.executable, [sys.executable, "-m", "uvicorn", "server:app", "--host", ip, "--port", str(PORT),
                                "--ssl-keyfile", str(key), "--ssl-certfile", str(crt)], env)


if __name__ == "__main__":
    main()
