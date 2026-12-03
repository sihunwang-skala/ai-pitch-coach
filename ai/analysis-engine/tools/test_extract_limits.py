"""엔진 크기 한도를 백엔드·화면보다 조금 크게 (12/3, 인서 #294: 문서 300MB·영상 3GiB).

무엇
  ① 기본값: MEDIA_MAX_MB 3584(영상 3GiB + 512MB), EXTRACT_MAX_MB 320(RFP·제안서 300MB + 20MB) — 백엔드 한도보다 커야 함
  ② /api/extract: 한도를 넘으면 400 "…MB 넘는 파일은 받지 않음", 한도 안이면 그대로 읽음(1MB 넘어 디스크 임시 파일이 된 파일도)
  ③ hwpx·docx·pdf·txt가 임시 파일 그대로(통째로 읽지 않고) 읽힘 — 1MB 넘는 파일로 Starlette가 디스크에 둔 경우
  ④ 바이트로 부르던 예전 호출(H.hwpx_text(bytes)·M.docx_text(bytes))도 그대로 됨
  ⑤ 경계: 한도와 같은 크기 → 200, 1바이트 더 → 400 (#295 인서 님 리뷰)
  ⑥ 큰 PDF(1MB 넘어 임시 파일)도 읽음 / extract_text가 async가 아님(스레드풀에서 돌아 이벤트 루프를 막지 않음, 리뷰 P2)
  ⑦ 영상 받기: Content-Length가 한도를 넘으면 받기 전에 막고, 한 바이트도 디스크에 쓰지 않음(리뷰 P1 덤)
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
# 백엔드 값: 영상 VideoService 3GiB, 문서는 #294가 우선 80MiB → 엔진 배포 뒤 300MiB로 올림. 더 큰 쪽(300)보다 커야 함
check("① 엔진 한도 > 백엔드 한도(영상 3GiB·문서 최대 300MB)", (server.MEDIA_MAX_MB > 3072, server.EXTRACT_MAX_MB > 300), (True, True))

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

# ⑤ 경계 (txt로: 크기를 바이트 단위로 맞추기 쉬움)
server.EXTRACT_MAX_MB = 1
try:
    line = b"hanbit city proposal text line\n"
    exact = (line * (1024 * 1024 // len(line) + 1))[:1024 * 1024]
    r = c.post("/api/extract", files={"file": ("a.txt", exact, "text/plain")})
    check("⑤ 한도와 같은 1MiB → 200", r.status_code, 200)
    r = c.post("/api/extract", files={"file": ("a.txt", exact + b"x", "text/plain")})
    check("⑤ 1바이트 더 → 400", r.status_code, 400)
finally:
    server.EXTRACT_MAX_MB = old

# ⑥ 큰 PDF (글자 있는 쪽 + 큰 덧붙임 → 1MB 넘음) / async 아님
import inspect  # noqa: E402
from pypdf import PdfWriter  # noqa: E402
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject  # noqa: E402
w = PdfWriter()
for i in range(40):
    pg = w.add_blank_page(612, 792)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    pg[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): w._add_object(font)})})
    cs = DecodedStreamObject()
    cs.set_data(f"BT /F1 12 Tf 72 700 Td (Page {i} Hanbit city call center proposal evaluation 300 calls 90 percent) Tj ET".encode())
    pg[NameObject("/Contents")] = w._add_object(cs)
w.add_attachment("pad.bin", bytes(range(256)) * (6 * 1024 * 4))  # 약 6MB
buf = io.BytesIO(); w.write(buf)
pdf = buf.getvalue()
r = c.post("/api/extract", files={"file": ("rfp.pdf", pdf, "application/pdf")})
check(f"⑥ {len(pdf) // 1024 // 1024}MB PDF(임시 파일) 40쪽 읽음", (r.status_code, r.json().get("pages")), (200, 40))
check("⑥ extract_text는 def(스레드풀)", inspect.iscoroutinefunction(server.extract_text), False)

# ⑦ 영상 받기 Content-Length 미리 막기
import tempfile  # noqa: E402
import httpx  # noqa: E402


class FakeResp:
    status_code = 200
    headers = {"content-length": str(server.MEDIA_MAX_MB * 1024 * 1024 + 1)}
    pulled = 0

    def iter_bytes(self, n):
        FakeResp.pulled += 1
        yield b"x" * n

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


real_stream = httpx.stream
httpx.stream = lambda *a, **k: FakeResp()
try:
    with tempfile.TemporaryDirectory() as d:
        dest = Path(d) / "v.mp4"
        try:
            server._download("https://example.com/v.mp4", dest)
            got = "통과"
        except RuntimeError as e:
            got = str(e)
        check("⑦ Content-Length가 한도 넘으면 받기 전에 막음", (got, FakeResp.pulled, dest.exists()),
              (f"영상이 {server.MEDIA_MAX_MB}MB를 넘음", 0, False))
finally:
    httpx.stream = real_stream

check("④ 바이트로 부르는 hwpx_text", BODY in H.hwpx_text(hwpx(BODY)), True)
check("④ 바이트로 부르는 docx_text", BODY in M.docx_text(docx), True)
check("④ 열린 파일로 부르는 hwpx_text", BODY in H.hwpx_text(io.BytesIO(big_hwpx)), True)

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
