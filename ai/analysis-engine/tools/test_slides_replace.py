"""POST /api/projects/{id}/slides의 replace_script 시험 (구현기록 96, PR #93 답글).

무엇을: 발표 자료를 새 버전으로 다시 올릴 때 스크립트(script_text)가 새 파일 노트를 따르는지
입력: 이 파일이 직접 만든 작은 pptx(노트 있음·없음)와 글자 1쪽 PDF — 실제 자료 없음. 발표 건은 임시 폴더에 만들어 data/는 안 건드림
판정: 아래 assert가 모두 통과하면 통과
  1. 노트 있는 pptx(v1) → 스크립트가 v1 노트로 채워짐
  2. replace_script=true + 노트 있는 pptx(v2) → v2 노트로 바뀜
  3. replace_script=true + 노트 없는 pptx → 스크립트 비움, script_cleared=true (고치기 전엔 v2 노트가 남았음)
  4. replace_script=true + pdf → 스크립트 비움 (팀 앱이 pptx 다음에 pdf를 올린 경우)
  5. replace_script 없이(기본) 노트 없는 파일 → 적어 둔 스크립트 그대로, script_cleared=false (엔진 개발 화면 동작 그대로)
  6. replace_script 없이 노트 있는 pptx + 적어 둔 스크립트 → script_kept=true, 그대로
실행: python tools/test_slides_replace.py (엔진 폴더에서)
"""
import io
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" ' \
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" ' \
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
REL = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'


def make_pptx(slides):
    """slides = [(슬라이드 글자, 노트 글자 또는 None)] → pptx 바이트 (pptx_slides가 읽는 부분만)"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        ids = "".join(f'<p:sldId id="{256 + i}" r:id="rId{i}"/>' for i in range(1, len(slides) + 1))
        z.writestr("ppt/presentation.xml", f"<p:presentation {P}><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>")
        rels = "".join(f'<Relationship Id="rId{i}" Target="slides/slide{i}.xml"/>' for i in range(1, len(slides) + 1))
        z.writestr("ppt/_rels/presentation.xml.rels", f"<Relationships {REL}>{rels}</Relationships>")
        for i, (text, note) in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml",
                       f"<p:sld {P}><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p>"
                       f"</p:txBody></p:sp></p:spTree></p:cSld></p:sld>")
            if note is None:
                continue
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels",
                       f'<Relationships {REL}><Relationship Id="rId9" Target="../notesSlides/notesSlide{i}.xml"/></Relationships>')
            z.writestr(f"ppt/notesSlides/notesSlide{i}.xml",
                       f'<p:notes {P}><p:cSld><p:spTree><p:sp><p:nvSpPr><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr>'
                       f"<p:txBody><a:p><a:r><a:t>{note}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:notes>")
    return buf.getvalue()


def make_pdf(*, blank=False):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    w = PdfWriter()
    page = w.add_blank_page(width=200, height=200)
    if not blank:
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F"): font})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F 12 Tf 10 25 Td (Rehearsal) Tj ET")
        page[NameObject("/Contents")] = w._add_object(stream)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def main():
    from fastapi.testclient import TestClient
    import server
    tmp = tempfile.TemporaryDirectory()
    server.PROJECTS = Path(tmp.name)  # 시험 발표 건이 data/projects에 남지 않게
    c = TestClient(server.app)
    pid = c.post("/api/projects", json={"title": "시험 발표 건"}).json()["id"]

    def up(name, data, replace=None):
        url = f"/api/projects/{pid}/slides" + ("?replace_script=true" if replace else "")
        r = c.post(url, files={"file": (name, data, "application/octet-stream")})
        assert r.status_code == 200, r.text
        return r.json(), c.get(f"/api/projects/{pid}").json().get("script_text", "")

    v1 = make_pptx([("개요", "첫 버전 노트 하나"), ("결론", "첫 버전 노트 둘")])
    v2 = make_pptx([("개요", "둘째 버전 노트"), ("결론", None)])
    bare = make_pptx([("개요", None), ("결론", None)])

    j, s = up("slides.pptx", v1, replace=True)  # 1
    assert "첫 버전 노트 하나" in s and j["script_from_notes"] and not j["script_cleared"], (j, s)
    j, s = up("slides.pptx", v2, replace=True)  # 2
    assert "둘째 버전 노트" in s and "첫 버전" not in s, s
    j, s = up("slides.pptx", bare, replace=True)  # 3
    assert s == "" and j["script_cleared"] and not j["script_from_notes"], (j, s)
    up("slides.pptx", v1, replace=True)
    j, s = up("slides.pdf", make_pdf(), replace=True)  # 4
    assert s == "" and j["script_cleared"], (j, s)

    c.put(f"/api/projects/{pid}", json={"script_text": "[슬라이드 1]\n직접 적은 대본"})
    j, s = up("slides.pptx", bare)  # 5
    assert s == "[슬라이드 1]\n직접 적은 대본" and not j["script_cleared"], (j, s)
    j, s = up("slides.pptx", v1)  # 6
    assert s == "[슬라이드 1]\n직접 적은 대본" and j["script_kept"], (j, s)
    # 글 없는 PDF는 이미 등록한 자료/대본을 비우기 전에 거절한다.
    before = c.get(f"/api/projects/{pid}").json()
    rejected = c.post(f"/api/projects/{pid}/slides?replace_script=true",
                      files={"file": ("blank.pdf", make_pdf(blank=True), "application/pdf")})
    assert rejected.status_code == 400 and c.get(f"/api/projects/{pid}").json() == before
    j, _ = up("slides.pptx", make_pptx([("첫 장", None), ("", None)]))
    assert j["pages_without_text"] == [2] and j["titles"] == ["첫 장", ""], j
    j, s = up("slides.pptx", make_pptx([("", "이미지를 설명하는 노트")]), replace=True)
    assert j["pages_without_text"] == [1] and "이미지를 설명하는 노트" in s
    print("통과: 9개")


if __name__ == "__main__":
    main()
