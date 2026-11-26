"""POST /api/extract의 docx 읽기 시험 (구현기록 95).

무엇을: analysis.messages.docx_text와 /api/extract 엔드포인트가 docx 본문을 빠짐없이, 순서대로, 표를 행 단위로 뽑는지
입력: 이 파일이 직접 만든 작은 docx(가상 RFP 문장·평가항목 표) — 실제 자료 없음. 그 밖에 깨진 파일·hwp·doc·빈 docx
판정: 아래 assert가 모두 통과하면 통과
  1. 문단 순서: 제목 → 문단 → 표 → 끝 문단 순서 그대로
  2. 표: 한 행이 "칸 | 칸 | 칸" 한 줄 (RFP 평가항목·배점 표가 숫자 대조에 쓰이게)
  3. 글자 조각이 나뉜 문단("정답" + "률 95%")이 한 낱말로 이어짐, 탭은 공백, 줄바꿈은 줄바꿈
  4. &amp; 같은 XML 글자가 풀림("R&D")
  5. 머리글(header1.xml)의 글자는 안 들어감
  7. 표 안의 표: 바깥 표 행이 끊기지 않고, 안쪽 표 글자는 그 칸에 합쳐짐("기술 방안 | 보안 15 성능 15 | 30" 다음 "합계 |  | 100")
  8. 칸 안 줄바꿈·여러 문단은 공백으로(한 행이 여러 줄로 쪼개지지 않음), 지운 글자(변경 추적)는 빠짐
  (7·8은 정규식으로 읽던 첫 판이 HTTP 시험에서 틀린 것, 구현기록 95)
  9. 목록(머리말)은 멀쩡한데 압축 데이터가 깨진 docx도 500이 아니라 ValueError → 400 (PR #91 리뷰 1)
  6. 엔드포인트: docx는 200과 {text, pages: null, chars}, 깨진 docx·.hwp·.doc·글자 없는 docx는 400
실행: python tools/test_extract_docx.py (엔진 폴더에서)
"""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis.messages import docx_text  # noqa: E402

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def make_docx(body_xml, header=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {W}><w:body>{body_xml}<w:sectPr/></w:body></w:document>')
        if header:
            z.writestr("word/header1.xml", f'<w:hdr {W}><w:p><w:r><w:t>{header}</w:t></w:r></w:p></w:hdr>')
    return buf.getvalue()


def p(*runs, ppr=True):
    pr = '<w:pPr><w:pStyle w:val="Heading1"/></w:pPr>' if ppr else ""
    return "<w:p>" + pr + "".join(f"<w:r>{r}</w:r>" for r in runs) + "</w:p>"


def cell(text):
    return f'<w:tc><w:tcPr><w:tcW w:w="2000"/></w:tcPr><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>'


BODY = (
    p('<w:t>한빛시 AI 민원 안내 서비스 RFP</w:t>')
    + p('<w:t xml:space="preserve">시범 운영 기간 정답</w:t>', '<w:t>률 95%</w:t>', ppr=False)
    + p('<w:t>항목</w:t>', '<w:tab/>', '<w:t>설명</w:t>', '<w:br/>', '<w:t>둘째 줄</w:t>', ppr=False)
    + '<w:tbl><w:tblPr><w:tblW w:w="0"/></w:tblPr>'
    + "<w:tr>" + cell("평가항목") + cell("배점") + cell("비고") + "</w:tr>"
    + "<w:tr>" + cell("기술 이해도") + cell("30") + cell("R&amp;D 포함") + "</w:tr>"
    + "</w:tbl>"
    + p('<w:t>끝 문단</w:t>', ppr=False)
)


def tc_multi(*paras):
    return "<w:tc>" + "".join(f"<w:p><w:r>{x}</w:r></w:p>" for x in paras) + "</w:tc>"


NESTED = (
    "<w:tbl>"
    + "<w:tr>" + cell("평가항목") + cell("세부 내용") + cell("배점") + "</w:tr>"
    + "<w:tr>" + cell("사업 이해도") + tc_multi("<w:t>과업 범위</w:t><w:br/><w:t>현황 분석</w:t>", "<w:t>둘째 문단</w:t>") + cell("20") + "</w:tr>"
    + "<w:tr>" + cell("기술 방안") + "<w:tc><w:tbl><w:tr>" + cell("보안") + cell("15") + "</w:tr><w:tr>" + cell("성능") + cell("15")
    + "</w:tr></w:tbl><w:p/></w:tc>" + cell("30") + "</w:tr>"
    + "<w:tr>" + cell("합계") + "<w:tc><w:p/></w:tc>" + cell("100") + "</w:tr>"
    + "</w:tbl>"
    + p('<w:t>표 뒤 문단</w:t>', '<w:delText>지운 글자</w:delText>', ppr=False)
)


def test_nested():
    lines = docx_text(make_docx(NESTED)).splitlines()
    assert lines == ["평가항목 | 세부 내용 | 배점",
                     "사업 이해도 | 과업 범위 현황 분석 둘째 문단 | 20",
                     "기술 방안 | 보안 15 성능 15 | 30",
                     "합계 |  | 100",
                     "표 뒤 문단"], lines
    print("겹친 표·칸 줄바꿈 시험 통과:", lines)


def corrupt_docx():
    """목록은 그대로 두고 word/document.xml의 압축 데이터 가운데만 망가뜨린 docx (PR #91 리뷰 1)"""
    raw = bytearray()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", f'<w:document {W}><w:body>' + p("<w:t>내용</w:t>") * 400 + "</w:body></w:document>")
    raw = bytearray(buf.getvalue())
    info = zipfile.ZipFile(io.BytesIO(bytes(raw))).getinfo("word/document.xml")
    start = info.header_offset + 30 + len(info.filename.encode()) + len(info.extra)
    for i in range(start + 10, start + 40):
        raw[i] ^= 0xFF
    zipfile.ZipFile(io.BytesIO(bytes(raw))).namelist()  # 목록은 읽힘(머리말 멀쩡)
    return bytes(raw)


def test_corrupt():
    try:
        docx_text(corrupt_docx())
        raise AssertionError("압축이 깨졌는데 통과함")
    except ValueError as e:
        assert "읽지 못함" in str(e), e
    print("압축 깨진 docx 시험 통과")


def test_function():
    t = docx_text(make_docx(BODY, header="머리글 글자"))
    lines = t.splitlines()
    assert lines[0] == "한빛시 AI 민원 안내 서비스 RFP", lines
    assert lines[1] == "시범 운영 기간 정답률 95%", lines           # 3. 조각 잇기
    assert lines[2] == "항목 설명" and lines[3] == "둘째 줄", lines   # 3. 탭·줄바꿈
    assert lines[4] == "평가항목 | 배점 | 비고", lines                 # 2. 표 한 행 = 한 줄
    assert lines[5] == "기술 이해도 | 30 | R&D 포함", lines            # 4. &amp; 풀기
    assert lines[6] == "끝 문단", lines                                # 1. 순서
    assert "머리글" not in t                                           # 5. 머리글 뺌
    for bad, why in ((b"not a zip", "docx 파일이 아님"), (make_docx("")[:0] + b"PK\x05\x06" + b"\0" * 18, "")):
        try:
            docx_text(bad)
            raise AssertionError("깨진 파일인데 통과함")
        except ValueError as e:
            assert why in str(e), e
    print("함수 시험 통과:", lines)


def test_endpoint():
    from fastapi.testclient import TestClient
    import server
    c = TestClient(server.app)
    ok = c.post("/api/extract", files={"file": ("rfp.docx", make_docx(BODY), "application/octet-stream")})
    assert ok.status_code == 200, ok.text
    j = ok.json()
    assert j["pages"] is None and j["chars"] == len(j["text"]) and "기술 이해도 | 30" in j["text"], j
    cases = [("rfp.docx", b"broken"), ("rfp.hwp", b"HWP Document File"), ("rfp.doc", b"\xd0\xcf\x11\xe0"),
             ("empty.docx", make_docx(p("<w:t>짧음</w:t>"))), ("corrupt.docx", corrupt_docx())]
    for name, data in cases:
        r = c.post("/api/extract", files={"file": (name, data, "application/octet-stream")})
        assert r.status_code == 400, (name, r.status_code, r.text)
        print(f"  {name}: 400 {r.json()['detail']}")
    txt = c.post("/api/extract", files={"file": ("a.txt", "그대로 글자".encode(), "text/plain")})
    assert txt.status_code == 200 and txt.json()["text"] == "그대로 글자"   # 원래 동작(txt) 그대로
    print("엔드포인트 시험 통과")


if __name__ == "__main__":
    test_function()
    test_nested()
    test_corrupt()
    test_endpoint()
    print("통과")
