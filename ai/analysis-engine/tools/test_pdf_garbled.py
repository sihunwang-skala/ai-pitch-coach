"""깨진 글꼴 PDF 막기 시험 (구현기록 106).

무엇을: messages.hangul_garbled가 "엉뚱한 한글 몇 개로 몰린 글"만 깨짐으로 보고, POST /api/extract·발표 자료 PDF 올리기가 그런 PDF를 400으로 막는지
입력: ① 문자열 — 실제 깨진 PDF에서 pypdf가 뽑은 모양("한한한 AI 한한 …", 11/27 LibreOffice PDF), 정상 대본(가상 한빛시 대본)
      ② 엔드포인트 — PDF 읽기 함수를 깨진 글을 돌려주게 바꿔 끼움(깨진 PDF는 만드는 컴퓨터마다 달라 파일로 재현이 어려워서)
      ③ 있으면: 실제 깨진 PDF(환경 변수 GARBLED_PDF로 경로), 실제 공공 RFP 84쪽(07_리허설_대본) — 없으면 건너뜀
판정: 아래 assert 모두 통과
  1. 깨진 글 → 상위 3글자 비율 > 0.5로 깨짐, 정상 대본 → None, 한글 100자 미만 → None(짧은 글은 안 봄)
  2. /api/extract: 깨진 글이면 400("엉뚱한 한글"), 정상 글이면 200
  3. 발표 자료 PDF 올리기: 깨진 글이면 400이고 발표 건 slides_text가 바뀌지 않음, pptx는 검사 안 함
  4. (있으면) 실제 깨진 PDF 400, 실제 공공 RFP 200
실행: .venv/bin/python tools/test_pdf_garbled.py (엔진 폴더에서, 실제 깨진 PDF가 있으면 GARBLED_PDF=경로 를 앞에)
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import messages as M  # noqa: E402

GARBLED = ("한한한 AI 한한 한한 한한한 한한 한한\n한한한한한\n연연연 연연 연연연연연. 연연연·연연연연 연연·연연연 연연연 연연연 연연 연연 "
           "연연연 연연 연연·연연·연연연 연연연연연연.\n2026. 11. · 연연연 연연연연연\n1. 사사 사사\n사사사 연연연 AI 연연 연연 연연연 연연 연연\n") * 2
NORMAL = ("한빛시 민원 콜센터에는 하루 평균 천이백 통의 전화가 들어옵니다. 그중 육십이 퍼센트는 여권 발급 서류, 쓰레기 배출 요일처럼 "
          "이미 답이 정해진 질문입니다. 저희는 여섯 달 안에 반복 문의를 밤낮없이 바로 답하는 서비스로 바꾸겠습니다. "
          "모든 처리는 한빛시 전산실 내부 서버에서 하고 개인정보는 외부로 보내지 않습니다.")


def main():
    # 1. 판정
    g = M.hangul_garbled(GARBLED)
    assert g and g > 0.5, g
    assert M.hangul_garbled(NORMAL) is None
    assert M.hangul_garbled("한한한 연연연") is None  # 한글 100자 미만은 안 봄
    print(f"1 통과: 깨진 글 상위 3글자 {g:.0%}, 정상 글·짧은 글은 None")

    from fastapi.testclient import TestClient
    import server
    from analysis import document_worker
    c = TestClient(server.app)
    pdf_bytes = b"%PDF-1.4 fake"  # 읽기 함수를 바꿔 끼우므로 내용은 상관없음

    # 2. /api/extract
    class FakeReader:
        def __init__(self, *_):
            self.pages = [object()]
    import pypdf  # 엔드포인트가 함수 안에서 불러오므로 먼저 불러 둔 모듈의 PdfReader를 바꿔 끼움
    real_worker = server._run_document_worker
    server._run_document_worker = document_worker.process
    orig_reader, orig_text = sys.modules["pypdf"].PdfReader, document_worker.pdf_text_pages  # /api/extract는 pdf_text_pages를 씀 (#307)
    try:
        sys.modules["pypdf"].PdfReader = FakeReader
        document_worker.pdf_text_pages = lambda reader: (GARBLED, [])
        r = c.post("/api/extract", files={"file": ("rfp.pdf", pdf_bytes, "application/pdf")})
        assert r.status_code == 400 and "엉뚱한 한글" in r.json()["detail"], (r.status_code, r.text)
        document_worker.pdf_text_pages = lambda reader: (NORMAL, [])
        r = c.post("/api/extract", files={"file": ("rfp.pdf", pdf_bytes, "application/pdf")})
        assert r.status_code == 200, r.text
    finally:
        sys.modules["pypdf"].PdfReader, document_worker.pdf_text_pages = orig_reader, orig_text
    print("2 통과: /api/extract 깨진 글 400, 정상 글 200")

    # 3. 발표 자료 PDF 올리기 (임시 데이터 폴더 — 실제 data/ 안 건드림)
    # PROJECTS·DATA는 finally에서 되돌린다 — 나중에 시험을 한 번에 돌려도 다음 시험이 임시 폴더를 보지 않게 (PR #100 리뷰)
    tmp = Path(tempfile.mkdtemp())
    orig_dirs = server.PROJECTS, server.DATA
    orig_load = M.load_slides
    try:
        server.PROJECTS, server.DATA = tmp / "projects", tmp / "sessions"
        server.PROJECTS.mkdir()
        server.DATA.mkdir()
        pid = c.post("/api/projects", json={"title": "깨진 PDF 시험"}).json()["id"]
        M.load_slides = lambda path: [{"n": 1, "text": GARBLED, "notes": "", "hidden": False}]
        r = c.post(f"/api/projects/{pid}/slides", files={"file": ("slides.pdf", pdf_bytes, "application/pdf")})
        assert r.status_code == 400 and "엉뚱한 한글" in r.json()["detail"], (r.status_code, r.text)
        assert not (c.get(f"/api/projects/{pid}").json().get("slides_text") or ""), "막았는데 슬라이드 글이 저장됨"
        print("3 통과: 발표 자료 PDF 깨진 글 400, 발표 건은 그대로")
        # 3-1. 망가진 파일은 500이 아니라 400 (PR #100 리뷰 질문 2, 구현기록 107). 진짜 읽기 함수로 (바꿔 끼우지 않음)
        M.load_slides = orig_load
        server._run_document_worker = real_worker
        for name, data in [("broken.pptx", b"not a zip"), ("broken.pdf", b"%PDF-1.4 cut"), ("empty.pdf", b"")]:
            r = c.post(f"/api/projects/{pid}/slides", files={"file": (name, data, "application/octet-stream")})
            assert r.status_code == 400 and "읽지 못함" in r.json()["detail"], (name, r.status_code, r.text[:200])
        assert not (c.get(f"/api/projects/{pid}").json().get("slides_text") or ""), "망가진 파일인데 슬라이드 글이 저장됨"
        print("3-1 통과: 망가진 pptx·pdf 400, 발표 건은 그대로")
    finally:
        M.load_slides = orig_load
        server.PROJECTS, server.DATA = orig_dirs
        server._run_document_worker = real_worker

    # 4. 실제 파일 (있을 때만)
    import os
    real = [(Path(os.environ.get("GARBLED_PDF", "/없음")), 400),  # 실제 깨진 PDF가 있으면 경로를 GARBLED_PDF로
            (ROOT.parent / "07_리허설_대본" / "혁신U-LMS" / "제안요청서(혁신U-LMS_재공고).pdf", 200),
            (ROOT.parent / "07_리허설_대본" / "촬영_1127" / "03_제안요청서_한빛시.pdf", 200)]
    for path, want in real:
        if not path.exists():
            print(f"4 건너뜀(파일 없음): {path.name}")
            continue
        r = c.post("/api/extract", files={"file": (path.name, path.read_bytes(), "application/pdf")})
        assert r.status_code == want, (path.name, r.status_code, r.text[:200])
        print(f"4 통과: {path.name} → {r.status_code}")
    print("통과")


if __name__ == "__main__":
    main()
