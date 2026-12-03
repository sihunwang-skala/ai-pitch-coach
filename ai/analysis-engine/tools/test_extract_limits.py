"""엔진 크기 한도를 백엔드·화면보다 조금 크게 (12/3, 인서 #294: 문서 300MB·영상 3GiB).

무엇
  ① 기본값: MEDIA_MAX_MB 3584(영상 3GiB + 512MB), EXTRACT_MAX_MB 320(RFP·제안서 300MB + 20MB) — 백엔드 한도보다 커야 함
  ② /api/extract: 한도를 넘으면 400 "…MB 넘는 파일은 받지 않음", 한도 안이면 그대로 읽음(1MB 넘어 디스크 임시 파일이 된 파일도)
  ③ hwpx·docx·pdf·txt가 임시 파일 그대로(통째로 읽지 않고) 읽힘 — 1MB 넘는 파일로 Starlette가 디스크에 둔 경우
  ④ 바이트로 부르던 예전 호출(H.hwpx_text(bytes)·M.docx_text(bytes))도 그대로 됨
방법: 한도를 1MB로 낮춘 뒤 2MB 파일로 400 확인(300MB 파일을 만들지 않으려고). 실행: .venv/bin/python tools/test_extract_limits.py
"""
import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402
from analysis import hwp as H, messages as M  # noqa: E402
from test_extract_docx import make_docx  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


def hwpx(text, pad=0):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/hwp+zip")
        z.writestr("Contents/section0.xml",
                   '<hs:sec xmlns:hs="h" xmlns:hp="p"><hp:p><hp:run><hp:t>' + text + "</hp:t></hp:run></hp:p></hs:sec>")
        if pad:
            z.writestr("BinData/pad.bin", bytes(range(256)) * (pad // 256), compress_type=zipfile.ZIP_STORED)
    return buf.getvalue()


check("① 영상 한도 기본 3584MB", server.MEDIA_MAX_MB, 3584)
check("① 글 뽑기 한도 기본 320MB", server.EXTRACT_MAX_MB, 320)
check("① 엔진 한도 > 백엔드 한도(영상 3GiB·문서 300MB)", (server.MEDIA_MAX_MB > 3072, server.EXTRACT_MAX_MB > 300), (True, True))

c = TestClient(server.app)
BODY = "한빛시 민원 안내 서비스 구축 사업 제안요청서 본문입니다. 평가 항목과 배점은 아래 표와 같습니다."
PAD = 2 * 1024 * 1024  # 2MB — Starlette 메모리 한도(1MB)를 넘겨 디스크 임시 파일이 되게
big_hwpx = hwpx(BODY, PAD)
r = c.post("/api/extract", files={"file": ("rfp.hwpx", big_hwpx, "application/octet-stream")})
check("③ 2MB hwpx(임시 파일) 읽음", (r.status_code, BODY in r.json().get("text", "")), (200, True))
docx = make_docx(f"<w:p><w:r><w:t>{BODY}</w:t></w:r></w:p>")
r = c.post("/api/extract", files={"file": ("rfp.docx", docx, "application/octet-stream")})
check("③ docx 읽음", (r.status_code, BODY in r.json().get("text", "")), (200, True))
r = c.post("/api/extract", files={"file": ("a.txt", (BODY + "\n") * 30000, "text/plain")})
check("③ 큰 txt 읽음", (r.status_code, r.json().get("text", "").count("한빛시")), (200, 30000))

old = server.EXTRACT_MAX_MB
server.EXTRACT_MAX_MB = 1
try:
    r = c.post("/api/extract", files={"file": ("rfp.hwpx", big_hwpx, "application/octet-stream")})
    check("② 한도 넘으면 400", (r.status_code, r.json().get("detail")), (400, "1MB 넘는 파일은 받지 않음"))
    r = c.post("/api/extract", files={"file": ("rfp.hwpx", hwpx(BODY), "application/octet-stream")})
    check("② 한도 안이면 200", r.status_code, 200)
finally:
    server.EXTRACT_MAX_MB = old

check("④ 바이트로 부르는 hwpx_text", BODY in H.hwpx_text(hwpx(BODY)), True)
check("④ 바이트로 부르는 docx_text", BODY in M.docx_text(docx), True)
check("④ 열린 파일로 부르는 hwpx_text", BODY in H.hwpx_text(io.BytesIO(big_hwpx)), True)

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
