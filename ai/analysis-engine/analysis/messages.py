"""꼭 전달할 메시지 자동 추출 (결정기록 13).

입력은 발표 자료(슬라이드 글자)와 발표 스크립트. 사람이 메시지를 손으로 적지 않아도 되게,
발표의 핵심 문장 3~5개를 LLM이 뽑는다. 스크립트를 만드는 것이 아니다.

안전장치
- LLM은 메시지마다 근거 구절(quote)을 슬라이드나 스크립트에서 그대로 복사해야 한다.
  코드가 그 구절이 실제로 있는지 확인하고, 없으면 버린다 (만들어 낸 메시지 방지).
- 슬라이드 번호가 근거와 맞는지도 본다 (근거가 그 슬라이드나 그 슬라이드 대본에 있어야 함).
- 비슷한 메시지가 두 번 나오면 하나만 남긴다.
- 메시지 하나는 슬라이드 하나 내용만: 메시지 낱말의 70% 이상이 근거 슬라이드(글자+대본)에 있어야 남긴다.
  두 슬라이드를 섞은 메시지 때문에 전남 영상 6개가 모두 "빠뜨림"으로 잘못 나온 일이 있다 (구현기록 32·33).
- 남은 메시지가 3개보다 적으면 버린 이유를 알려 주고 한 번 더 묻는다.

같은 자료로 다시 뽑으면 다른 문장이 나온다(LLM 흔들림). 그래서 발표 건마다 한 번 뽑아 저장해 두고 쓴다 (구현기록 31).

흐름: load_slides(파일) → [{n, text}] → extract(슬라이드, 스크립트) → {messages, dropped}
      서버 POST /api/projects/{id}/messages/auto 가 extract를 부르고 발표 건에 M1, M2…로 저장한다.
"""
import math
import posixpath
import re
from collections import Counter
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unicodedata import normalize

from . import crosscheck, llm, pdf_fonts
from .document_limits import DocumentArchive, check_pages, check_chars

# LLM 답 형식: 메시지마다 text(주장 한 문장), slide(번호), quote(근거 구절 그대로 복사), why(고른 이유)
SCHEMA = {"type": "object", "properties": {"messages": {"type": "array", "items": {"type": "object", "properties": {
    "text": {"type": "string"}, "slide": {"type": "integer"}, "quote": {"type": "string"}, "why": {"type": "string"}},
    "required": ["text", "slide", "quote", "why"]}}}, "required": ["messages"]}

SYSTEM = """너는 제안 발표 코치다. 발표 자료(슬라이드별 글자)와 발표 스크립트를 받는다.
평가위원 머릿속에 반드시 남아야 할 '꼭 전달할 메시지'를 3~5개 고른다.
- text: 발표자가 말로 전달해야 할 핵심 주장 한 문장(20~60자). 슬라이드 제목을 그대로 베끼지 말고 주장으로 쓴다.
  좋은 예: "착수 3개월 안에 동작하는 MVP를 시연한다". 나쁜 예: "추진 일정"
- slide: 그 메시지가 나오는 슬라이드 번호
- quote: 근거 구절. 그 슬라이드의 글자나 스크립트에서 고치지 말고 그대로 복사(10~50자)
- why: 왜 꼭 전달해야 하는지(평가 관점, 20자 안팎)
고르는 순서: 발표의 결론·약속(숫자·기한 포함) > 차별점 > 사업 이해. 표지·감사 인사는 고르지 않는다.
메시지 하나는 슬라이드 하나의 내용만으로 쓴다. 다른 슬라이드 내용을 섞지 않는다(예: 7번의 '3개월 안에 MVP 시연'과 8번의 '매일 쓰는 플랫폼'을 한 문장에 섞지 말 것). text의 핵심 낱말은 그 슬라이드 글자나 대본에 있는 낱말을 그대로 쓴다. 한국어로 답한다."""

MIN_SUPPORT = 0.7  # 메시지 낱말 중 근거 슬라이드(글자+대본)에 있는 비율. 이보다 낮으면 여러 슬라이드를 섞은 문장으로 본다
# 0.7 근거: 섞인 예전 M1 0.6(버려야 함), 정상 메시지 0.71~1.0(남겨야 함) 사이에서 고름 (구현기록 33). 실제 발표 2건으로 정한 값
# support()에서 세지 않는 흔한 낱말(허사). 처음엔 '있는·수·바로'까지 세어 정상 메시지가 0.67로 버려졌다 (구현기록 33)
STOP = {"한다", "합니다", "있다", "있습니다", "있는", "있게", "제공", "제공한다", "제공합니다", "통해", "위해", "그리고", "모든",
        "하는", "된다", "됩니다", "바로", "함께", "실제로", "가능하다", "가능합니다"}


def support(text, slide_text):
    """메시지 낱말이 슬라이드(글자+대본)에 얼마나 들어 있나. 한국어 조사를 대충 떼려고 3글자 이상 낱말은 앞 2글자로 본다.

    입력: 메시지 문장, 근거 슬라이드의 글자+그 슬라이드 대본 / 출력: 0~1 비율 (낱말이 없으면 0)
    한 글자 낱말과 STOP(허사)은 세지 않는다. 비율이 MIN_SUPPORT(0.7)보다 낮으면 _check가 메시지를 버린다.
    예: "착수 3개월 안에 전남 기업이 매일 쓰는 AI 플랫폼을 시연한다" vs 슬라이드 7 → 0.6 (8번 내용이 섞임) (구현기록 33)
    """
    words = [w for w in re.findall(r"[가-힣A-Za-z0-9]+", normalize("NFC", text)) if w not in STOP and len(w) >= 2]
    if not words:
        return 0.0
    hay = llm.norm(slide_text)
    stems = [llm.norm(w[:2] if re.match(r"[가-힣]", w) and len(w) >= 3 else w) for w in words]
    return sum(1 for x in stems if x and x in hay) / len(stems)


def _paragraphs(element):
    """DrawingML 문단을 읽는다. 실행 조각 사이의 공백과 명시적인 줄바꿈을 보존한다."""
    result = []
    for paragraph in element.findall(".//{*}p"):
        namespace = paragraph.tag.rpartition("}")[0] + "}"
        parts = []
        for node in paragraph.iter():
            if node.tag == namespace + "t":
                parts.append(node.text or "")
            elif node.tag == namespace + "br":
                parts.append("\n")
        text = "".join(parts).strip()
        if text:
            result.append(text)
    return result


# docx 본문(word/document.xml)을 너무 크게 풀지 않게 하는 한도. 압축을 풀면 수백 배로 커지는 파일(zip bomb)을 막는다.
# 300쪽 RFP도 본문 XML은 보통 수십 MB 안이라 50MB로 둠(설계값, 근거 기록 없음, 구현기록 95)
DOCX_MAX_XML = 50 * 1024 * 1024


def docx_text(data):
    """워드(docx) 파일 바이트에서 본문 글자를 뽑는다. 새 라이브러리 없이 zip 안의 XML을 파이썬 기본 XML 해석기로 읽는다 (구현기록 95).

    왜: RFP·제안서를 백엔드가 아닌 엔진 한 곳에서 읽기로 함(백엔드 요청 11/25). 엔진에는 pdf(pypdf)만 있었다.
        pptx처럼 zip을 직접 읽어 python-docx를 따로 넣지 않았다.
    입력: docx 파일 바이트 또는 열린 파일(/api/extract가 300MB까지 임시 파일 그대로 넘김, 12/3) / 출력: 글자(문단마다 줄바꿈, 표는 한 행을 " | "로 이어 한 줄)
    읽는 법
    - word/document.xml의 본문(<w:body>) 바로 아래를 위에서부터: 문단(<w:p>)·표(<w:tbl>)·내용 컨트롤(<w:sdt>) 순서대로
    - 문단: 글자(<w:t>)를 잇고, 탭(<w:tab/>)은 공백, 줄바꿈(<w:br/>·<w:cr/>)은 줄바꿈
    - 표: 행(<w:tr>)마다 칸(<w:tc>) 글자를 " | "로 이음 — RFP의 평가항목·배점 표가 한 줄씩 남아 숫자 대조·전략에 쓰임.
      칸 안의 줄바꿈·문단은 공백으로(한 행이 여러 줄로 쪼개지지 않게), 칸 안의 표는 그 칸 글자로 합침("보안 15 성능 15")
    - &amp; 같은 XML 글자는 해석기가 풂
    빼는 것: 머리글·바닥글·각주·메모(본문이 아님), 지운 글자(변경 추적 <w:delText>), 그림 속 글자
    처음엔 정규식으로 읽었는데, 표 안의 표에서 바깥 표가 끊기고 칸 안 줄바꿈이 행을 쪼갰다(HTTP 시험) → XML 해석기로 바꿈
    한계: 예전 형식 .doc(바이너리)는 못 읽음(부르는 쪽이 막음), 글상자(<w:txbxContent>) 글자는 문단 안 글자로 섞여 들어감
    실패: zip이 아니거나 word/document.xml이 없거나 너무 크거나 압축·XML이 깨졌거나 암호가 걸려 있으면 ValueError(문장은 화면에 그대로 보여도 되는 말)
    """
    import io
    if not isinstance(data, (bytes, bytearray)):
        data.seek(0)
    try:
        z = DocumentArchive(io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data)
    except zipfile.BadZipFile:
        raise ValueError("docx 파일이 아님 (예전 형식 .doc이면 워드에서 .docx나 PDF로 다시 저장해 주세요)")
    try:
        info = z.getinfo("word/document.xml")
    except KeyError:
        raise ValueError("docx 본문(word/document.xml)이 없음")
    if info.file_size > DOCX_MAX_XML:
        raise ValueError("docx 본문이 너무 큼 (풀었을 때 50MB 초과)")
    # 압축 풀기도 try 안에서: 머리말(목록)은 멀쩡한데 압축 데이터가 깨진 파일이면 BadZipFile·zlib.error·EOFError가 나서
    # 500이 되던 것을 400으로 (PR #91 리뷰 1)
    import zlib
    try:
        root = ET.fromstring(z.read(info))
    except (ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError):
        raise ValueError("docx 본문을 읽지 못함 (파일이 깨졌거나 암호가 걸려 있음)")
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    body = root.find(f"{w}body")
    if body is None:
        return ""

    def para(p):
        # 문단 안을 순서대로 훑어 글자·탭·줄바꿈만 모은다(지운 글자 <w:delText>는 태그가 달라 안 걸림)
        out = []
        for el in p.iter():
            if el.tag == f"{w}t":
                out.append(el.text or "")
            elif el.tag == f"{w}tab":
                out.append(" ")
            elif el.tag in (f"{w}br", f"{w}cr"):
                out.append("\n")
        return "".join(out).strip()

    def cell(tc):
        # 칸 안의 문단·표 글자를 모두 공백으로 이음(칸 안의 표도 여기서 함께) — 한 행이 한 줄로 남게
        # 문단마다 para()를 한 번만 부름(PR #91 리뷰 2)
        texts = (" ".join(para(p).split()) for p in tc.iter(f"{w}p"))
        return " ".join(t for t in texts if t)

    lines = []

    def walk(parent):
        for el in parent:
            if el.tag == f"{w}p":
                t = para(el)
                if t:
                    lines.append(t)
            elif el.tag == f"{w}tbl":
                for tr in el.findall(f"{w}tr"):
                    cells = [cell(tc) for tc in tr.findall(f"{w}tc")]
                    if any(cells):
                        lines.append(" | ".join(cells))
            elif el.tag == f"{w}sdt":  # 내용 컨트롤(목차 등) 안의 문단·표
                c = el.find(f"{w}sdtContent")
                if c is not None:
                    walk(c)

    walk(body)
    return "\n".join(lines).strip()


def _rels(z, path):
    """part의 관계 파일(_rels/…rels)을 {rId: 대상 경로}로. 대상은 zip 안 전체 경로로 바꾼다."""
    d, f = path.rsplit("/", 1)
    rp = f"{d}/_rels/{f}.rels"
    if rp not in z.namelist():
        return {}
    out = {}
    for rel in ET.fromstring(z.read(rp)).findall("{*}Relationship"):
        rid, target = rel.get("Id"), rel.get("Target")
        if rid and target and rel.get("TargetMode") != "External":
            out[rid] = posixpath.normpath(posixpath.join(d, target)).lstrip("/")
    return out


TITLE_QUANTITY = re.compile(
    r"(?:약\s*)?[+−-]?\d+(?:,\d{3})*(?:\.\d+)?\s*"
    r"(?:[%％]|명|통|건|개|곳|대|회|점|초|분|시간|일|주|개월|년|만\s*원|억\s*원|원|배|ms|MB|GB|TB|calls?|users?)?"
    r"(?:\s*(?:이상|이하|이내|미만|초과))?",
    re.IGNORECASE,
)


def _pptx_title(slide, slide_height, cover):
    # 제목 자리표시자가 있으면 글꼴 서식보다 우선한다.
    candidates = []
    for shape in slide.findall(".//{*}sp"):
        ph = shape.find("./{*}nvSpPr/{*}nvPr/{*}ph")
        is_title = ph is not None and ph.get("type") in ("title", "ctrTitle")
        paragraphs = _paragraphs(shape)
        if not paragraphs:
            continue
        text = " ".join(" ".join(paragraphs).split())
        if is_title:
            return text
        if TITLE_QUANTITY.fullmatch(text) or not any(c.isalpha() for c in text):
            continue
        sizes = [int(run.get("sz")) for run in shape.findall(".//{*}rPr") if (run.get("sz") or "").isdigit()]
        offset = shape.find("./{*}spPr/{*}xfrm/{*}off")
        x = offset.get("x") if offset is not None else None
        y = offset.get("y", "") if offset is not None else ""
        candidates.append((max(sizes, default=0), x, int(y) if y.isdigit() else None, text))

    if len({size for size, _, _, _ in candidates if size}) < 2:
        return ""
    positioned = [row for row in candidates if row[2] is not None]
    if slide_height and positioned:
        top = min(row[2] for row in positioned)
        # 표지는 여러 줄 큰 제목이 가운데에도 온다. 본문 장은 머리글 바로 아래 제목 구역만 본다.
        limit = slide_height * 0.65 if cover else min(top + slide_height * 0.15, slide_height * 0.45)
        candidates = [row for row in positioned if row[2] <= limit]
    else:
        candidates = candidates[:4]
    largest = max((row[0] for row in candidates), default=0)
    leaders = [(x, y, text) for size, x, y, text in candidates if size == largest and size > 0]
    if len(leaders) == 1:
        return leaders[0][2]
    if not leaders or any(x is None or y is None for x, y, _ in leaders):
        return ""
    leaders.sort(key=lambda row: row[1])
    # 1/100pt는 127 EMU. 왼쪽이 같고 연속된 줄만 하나의 제목으로 잇는다.
    if any(b[0] != a[0] or not 0 < b[1] - a[1] <= largest * 127 * 1.7 for a, b in zip(leaders, leaders[1:])):
        return ""
    return " ".join(text for _, _, text in leaders)


def _take_pptx_tables(slide):
    """표를 꺼내 XML에서 분리한다. 이후 본문 수집이 표 셀을 중복해서 읽지 않는다."""
    tables = []
    for graphic in slide.findall(".//{*}graphicData"):
        for table in graphic.findall("./{*}tbl"):
            rows = [["\n".join(_paragraphs(cell)) for cell in row.findall("./{*}tc")]
                    for row in table.findall("./{*}tr")]
            if rows:
                tables.append({"header": rows[0], "rows": rows[1:]})
            graphic.remove(table)
    return tables


def _table_text(table):
    """기존 slides_text 소비자가 각 수치의 머리글과 원문 조건을 함께 볼 수 있게 한다."""
    headers = [" ".join(cell.split()) for cell in table["header"]]
    used = set()
    for row in table["rows"]:
        parts = []
        for col, cell in enumerate(row):
            value = " ".join(cell.split())
            if value:
                header = headers[col] if col < len(headers) else ""
                parts.append(f"{header}: {value}" if header else value)
                used.add(col)
        if parts:
            yield " · ".join(parts)
    # 값이 한 번도 없는 열이나 머리글만 있는 표도 원문의 글을 보존한다.
    unused = [header for i, header in enumerate(headers) if header and i not in used]
    if unused:
        yield " · ".join(unused)


def table_lines(table):
    """표 하나 → "머리글: 값 · …" 줄 목록(지원 님 W-J4 _table_text와 같은 줄). 대본 다시 쓰기 재료(W-E6)가 씀."""
    return list(_table_text(table))


def pptx_slides(path):
    """pptx를 풀어 슬라이드별 글자와 발표자 노트를 꺼낸다 (python-pptx 없이 XML에서 a:t).

    입력: pptx 파일 경로
    출력: [{n, text: 슬라이드 본문과 머리글·값을 연결한 표 원문, tables: 머리글·데이터 행, notes: 노트 글자, hidden}]
    - 순서: ppt/presentation.xml의 슬라이드 목록(sldIdLst) 순서. 파일 이름(slide3.xml) 순서는 슬라이드를 옮기면
      발표 순서와 달라진다 (구현기록 34의 의심 6번, 38에서 고침). 목록을 못 읽으면 파일 이름 순서
    - 숨긴 슬라이드: 슬라이드 XML 맨 앞 <p:sld … show="0"> 이면 hidden. n은 숨긴 것도 세는 PowerPoint 번호
    - 노트: 슬라이드 관계 파일이 가리키는 notesSlide의 본문(placeholder type="body")만. 슬라이드 그림·번호 칸은 뺀다
    """
    out = []
    with DocumentArchive(path) as z:
        names = set(z.namelist())
        order = []
        slide_height = None
        if "ppt/presentation.xml" in names:
            rel = _rels(z, "ppt/presentation.xml")
            presentation = ET.fromstring(z.read("ppt/presentation.xml"))
            size = presentation.find("./{*}sldSz")
            if size is not None and size.get("cy", "").isdigit():
                slide_height = int(size.get("cy"))
            for slide_id in presentation.findall("./{*}sldIdLst/{*}sldId"):
                rid = next((value for key, value in slide_id.attrib.items() if key.endswith("}id")), None)
                if rel.get(rid) in names:
                    order.append(rel[rid])
        if not order:
            order = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                           key=lambda n: int(re.findall(r"\d+", n)[0]))
        check_pages(len(order))
        cover = True
        for i, part in enumerate(order, 1):
            slide = ET.fromstring(z.read(part))
            tables = _take_pptx_tables(slide)
            paragraphs = _paragraphs(slide)
            for table in tables:
                paragraphs.extend(_table_text(table))
            entry = {"n": i, "text": "\n".join(paragraphs), "tables": tables, "notes": "",
                     "hidden": slide.get("show") in ("0", "false")}
            title = _pptx_title(slide, slide_height, cover)
            if not entry["hidden"]:
                cover = False
            if title:
                entry["title"] = title
            for target in _rels(z, part).values():
                if "/notesSlides/" in target and target in names:
                    notes = ET.fromstring(z.read(target))
                    paragraphs = []
                    for shape in notes.findall(".//{*}sp"):
                        ph = shape.find("./{*}nvSpPr/{*}nvPr/{*}ph")
                        if ph is not None and ph.get("type") == "body":
                            paragraphs.extend(_paragraphs(shape))
                    entry["notes"] = "\n".join(paragraphs)
            out.append(entry)
    return out


# 노트의 시간 표시("[약 35초]", "[1분]")는 대본 태그로 읽히면 안 된다(줄 앞 [태그]는 동작 태그, script.parse_script)
TIME_CUE = re.compile(r"\[\s*(약\s*)?\d+(\.\d+)?\s*(초|분)[^\]]*\]\s*")


def notes_script(slides):
    """발표자 노트를 대본 모양("[슬라이드 N]\n대사")으로 만든다. 노트가 하나도 없으면 "".

    입력: pptx_slides 결과(숨긴 슬라이드는 빼고 넘긴다) / 출력: 발표 건 script_text에 그대로 넣을 글
    시간 표시는 지우고 동작 태그([손 들기] 등)는 남긴다. 노트가 빈 슬라이드는 구분 줄만 남겨 번호가 어긋나지 않게 한다.
    """
    if not any(s.get("notes") for s in slides):
        return ""
    return "\n\n".join(f"[슬라이드 {s['n']}]\n" + TIME_CUE.sub("", s.get("notes", "")).strip() for s in slides).strip()


# 깨진 글꼴 PDF 찾기 기준 (구현기록 106). 한글이 이만큼 이상일 때만 본다 — 너무 짧은 글은 몇 글자가 반복될 수 있어서
GARBLE_MIN_HANGUL = 100
# 많이 나온 한글 3개가 전체 한글에서 차지하는 비율이 이보다 크면 깨진 글로 본다.
# 근거(11/27 실측): 글꼴 정보가 없는 PDF(이 컴퓨터 셸의 LibreOffice로 만든 것)는 pypdf가 "한한한 연연연 사사"처럼 뽑아
#   상위 3글자 비율 1.00(서로 다른 한글 3개). 정상 PDF 31개(실제 공공 RFP 84쪽·Chrome·문서 PDF)는 0.06~0.12(서로 다른 한글 210~586개).
#   0.5는 두 무리 사이 한가운데보다 정상 쪽에서 훨씬 멀리 둔 값(정상 문서를 잘못 막지 않게)
GARBLE_TOP3_SHARE = 0.5


def hangul_garbled(text):
    """PDF에서 뽑은 글이 엉뚱한 한글로 깨졌는지. 깨졌으면 상위 3글자 비율(0~1), 아니면 None (구현기록 106).

    왜: 예전 확인(정상 글자 비율 70%)은 "한글·영문·숫자인가"만 봐서, 글꼴 정보가 깨진 PDF가 한글을 엉뚱한 한글로 바꿔도 통과했다.
        공공 RFP는 한글(hwp)에서 바꾼 PDF가 많고, 백엔드가 RFP·제안서를 자동으로 보내면(PR #98) 그 글이 rfp_text로 들어가
        숫자 대조·발표 전략이 쓰레기 글을 근거로 돈다.
    방법: 깨진 글은 몇 안 되는 글자가 계속 반복된다 → 한글 GARBLE_MIN_HANGUL자 이상일 때 상위 3글자 비율 > GARBLE_TOP3_SHARE
    한계: 이렇게 '몇 글자로 몰리는' 깨짐만 잡는다. 엉뚱한 글자로 고르게 흩어지는 깨짐은 실제 예시가 없어 확인 못 함
    """
    h = re.findall(r"[가-힣]", text or "")
    if len(h) < GARBLE_MIN_HANGUL:
        return None
    share = sum(n for _, n in Counter(h).most_common(3)) / len(h)
    return share if share > GARBLE_TOP3_SHARE else None


def pdf_slides(path):
    """슬라이드 PDF: 쪽 하나 = 슬라이드 하나.

    입력: pdf 파일 경로 / 출력: [{n, text}]. pypdf로 쪽마다 글자를 꺼낸다. 스캔(이미지) PDF는 글자가 없다 (구현기록 14).
    """
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    check_pages(len(reader.pages))
    pdf_fonts.restore_korean_cmaps(reader)
    slides = []
    chars = 0
    for number, page in enumerate(reader.pages, 1):
        # 제목 글꼴이 여러 실행 조각으로 나올 수 있다. 변환 행렬까지 적용한 실제
        # 크기·높이가 같은 조각끼리 모은 뒤, 추출한 본문의 한 줄과 일치할 때만 쓴다.
        lines = {}
        # 표지 제목은 중앙 아래에도 온다. 두 경우 모두 바닥글은 후보에서 뺀다.
        min_y = page.cropbox.bottom + page.cropbox.height * (0.2 if number == 1 else 0.5)

        def visit(text, cm, tm, font, size):
            if not text.strip() or page.rotation:
                return
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            if y < min_y:
                return
            height = size * math.hypot(tm[2] * cm[0] + tm[3] * cm[2], tm[2] * cm[1] + tm[3] * cm[3])
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            lines.setdefault((round(height, 1), round(y, 1)), []).append((x, pdf_fonts.clean_spacing(text)))

        text = pdf_fonts.extract_page_text(page, visitor_text=visit)
        chars += len(text)
        check_chars(chars)
        entry = {"n": number, "text": text}
        # 한 가지 크기만 쓰면 글꼴 크기로 제목을 구분할 근거가 없다.
        if len({size for size, _ in lines}) > 1:
            early = [line.strip() for line in text.splitlines()[:6]]
            visual = {}
            for key, parts in lines.items():
                fragments = sorted(parts, key=lambda part: part[0])
                candidate = "".join("".join(part.split()) for _, part in fragments)
                if any(c.isalpha() for c in candidate) and not TITLE_QUANTITY.fullmatch(candidate):
                    visual[candidate] = (*key, fragments[0][0])
            ranked = [(visual[k], i) for i, line in enumerate(early) if (k := "".join(line.split())) in visual]
            if ranked:
                (size, y, x), i = max(ranked)
                title = [early[i]]
                # 같은 글꼴·왼쪽 정렬로 바로 이어지는 다음 줄은 제목의 연속이다.
                for line in early[i + 1:]:
                    position = visual.get("".join(line.split()))
                    if not position:
                        break
                    next_size, next_y, next_x = position
                    if next_size != size or abs(next_x - x) > size * 0.25 or not 0 < y - next_y < size * 1.7:
                        break
                    title.append(line)
                    y = next_y
                entry["title"] = " ".join(title)
        slides.append(entry)
    return slides


def visible_pptx_slides(path):
    slides = pptx_slides(path)
    shown = [s for s in slides if not s["hidden"]]
    return [{**s, "n": i} for i, s in enumerate(shown, 1)], len(slides) - len(shown)


def load_slides(path):
    """발표 자료 파일을 읽는다: 확장자가 .pptx면 pptx_slides, 아니면 pdf_slides.

    출력 [{n, text, (pptx면) notes}]. 숨긴 슬라이드는 발표에서 보이지 않으므로 빼고, 남은 슬라이드를 1부터 다시 번호 매긴다
    (대본 [슬라이드 N]·리포트 슬라이드 표가 보이는 순서와 맞게). PDF는 숨김 개념이 없어 그대로.
    """
    p = Path(path)
    if p.suffix.lower() != ".pptx":
        return pdf_slides(p)
    shown, _ = visible_pptx_slides(p)
    return shown


def parse_slides_text(text, titles=None):
    """발표 건에 저장한 "[슬라이드 N]\n글자" 묶음 → [{n, text}]

    서버가 업로드 받은 슬라이드 글자를 발표 건의 slides_text 한 칸에 이 모양으로 저장해 두고, 쓸 때 다시 나눈다.
    """
    titles = titles.splitlines() if isinstance(titles, str) else titles or []
    out = []
    for m in re.finditer(r"\[슬라이드\s*(\d+)\]\n(.*?)(?=\n\[슬라이드\s*\d+\]|\Z)", text or "", re.S):
        n = int(m.group(1))
        slide = {"n": n, "text": m.group(2).strip()}
        if 0 < n <= len(titles) and titles[n - 1]:
            slide["title"] = titles[n - 1]
        out.append(slide)
    return out


def script_by_slide(script):
    """[슬라이드 N] 줄로 나뉜 스크립트 → {N: 글자}

    입력: 발표 스크립트 전체 / 출력: {슬라이드 번호: 그 슬라이드에서 할 대사(한 줄로 이음)}
    대사 속 [손바닥 펼침] 같은 동작 태그와 "/"(끊어 읽기 표시)는 지운다. 첫 [슬라이드 N] 앞의 줄은 0번에 모인다.
    """
    out, cur = {}, 0
    for line in (script or "").splitlines():
        m = re.match(r"\s*\[슬라이드\s*(\d+)", line)
        if m:
            cur = int(m.group(1))
            continue
        if line.strip():
            out[cur] = (out.get(cur, "") + " " + re.sub(r"\[[^\]]*\]|/+", " ", line)).strip()
    return out


def slide_titles(slides):
    """제목 자리표시자나 문서 배치로 얻은 제목을 우선하고, 없으면 본문의 앞줄을 쓴다.

    입력: [{n, text}] / 출력: 제목 목록(최대 40자). 발표 건 화면과 리포트의 슬라이드 표에 쓴다.
    """
    paragraphs = [[line.strip() for line in s["text"].splitlines() if line.strip()] for s in slides]
    first_lines = Counter(lines[0] for lines in paragraphs if lines)
    titles = []
    for slide, lines in zip(slides, paragraphs):
        if slide.get("title"):
            title = slide["title"]
        elif lines:
            repeated = len(slides) >= 3 and first_lines[lines[0]] > len(slides) / 2
            section = re.match(r"^\d{1,2}(?:\s|$)", lines[0])
            start = 1 if len(lines) > 1 and (repeated or section) else 0
            title = next((line for line in lines[start:] if not TITLE_QUANTITY.fullmatch(line)), lines[start])
        else:
            title = ""
        titles.append(title[:40])
    return titles


# ── 메시지 ID 고정 (W-E1, 작업문서 F4 · 12/3 찐최종본) ─────────────────────────────
# 왜: 예전에는 저장할 때마다 순서대로 M1, M2…를 다시 매겼다. 메시지 하나를 지우거나 순서를 바꾸면 같은 ID가 다른 메시지를
#     가리켜, 지난 회차와 맞추는 resolved_cards(scenes.py)·goals(goals.py)·부분 연습(C6)·사전 코칭 선택(C9)이 엉뚱한 메시지에 붙었다.
# 방법: 지금 저장된 메시지와 글(llm.norm: 띄어쓰기·문장부호 무시)이 같으면 그 ID를 그대로 쓰고, 새 글이면 번호를 1 올려 새 ID.
#      번호는 발표 건의 message_id_seq에 남겨, 지운 번호는 다시 쓰지 않는다(지운 뒤 같은 글을 다시 넣어도 새 번호 — 지난 회차의
#      그 ID 기록과 섞이지 않게). 같은 글이 두 번 오면 앞의 것만 기존 ID, 뒤의 것은 새 ID(ID가 겹치지 않게)
def _id_no(mid):
    """'M12' → 12, 모양이 다르면 0."""
    m = re.fullmatch(r"M(\d+)", str(mid or ""))
    return int(m.group(1)) if m else 0


_ID_RANGE = re.compile(r"(\d)\s*[~\-–]\s*(?=\d)")  # 범위 "10 - 20"·"10–20" → "10~20" (부호와 구별하려고 먼저 바꿈)
_ID_NUM = re.compile(r"([-+−]?)\s*(\d+(?:\.\d+)?(?:~\d+(?:\.\d+)?)?)\s*(%|퍼센트|프로)?")  # 부호·숫자·소수·범위·%


def _id_key(text):
    """같은 메시지인지 볼 비교 키 = 띄어쓰기·문장부호를 뺀 글(llm.norm) + 숫자 모양(부호·소수점·범위·%).

    llm.norm만 쓰면 소수점·범위 기호·부호·%까지 지워 "9.5%"↔"95%", "10~20건"↔"1020건"(#325 지원 님 리뷰 1),
    "-5%"↔"5%", "95%"↔"95"(재리뷰)가 같은 메시지가 돼 다른 수치에 지난 코칭이 붙었다.
    같게 보는 것: 띄어쓰기·문장 끝 부호, 천 단위 쉼표("1,200"="1200"), 범위의 물결·붙임표, "퍼센트"·"프로"="%"
    """
    t = re.sub(r"(?<=\d),(?=\d{3})", "", str(text or ""))
    t = _ID_RANGE.sub(r"\1~", t)
    t = re.sub(r"(?<=\d)\s*(퍼센트|프로)", "%", t)  # "95퍼센트" = "95%" (글 비교도 같게)
    nums = [("-" if sign in "-−" and sign else "+" if sign == "+" else "") + n + ("%" if pct else "")
            for sign, n, pct in _ID_NUM.findall(t)]
    return llm.norm(t) + "|" + "|".join(nums)


def assign_ids(prev, items, seq=None):
    """새 메시지 목록에 고정 ID를 붙인다.

    입력: prev 지금 저장된 메시지 [{id, text, …}], items 새로 저장할 메시지 [{text, …}](자르기·개수 제한은 부르는 쪽이 먼저),
         seq 지금까지 쓴 가장 큰 번호(발표 건의 message_id_seq, 없으면 prev의 가장 큰 번호)
    출력: (ID를 붙인 새 목록, 새 seq). items의 다른 칸(source·why·slide 등)은 그대로 두고 id만 덮어쓴다
    """
    prev = prev or []
    top = max([_id_no(m.get("id")) for m in prev] + [int(seq or 0)])
    free = {}  # 글 → 아직 안 쓴 기존 ID (앞에서부터)
    for m in prev:
        if _id_no(m.get("id")):
            free.setdefault(_id_key(m.get("text")), []).append(m["id"])
    out = []
    for m in items:
        same = free.get(_id_key(m.get("text")))
        if same:
            mid = same.pop(0)
        else:
            top += 1
            mid = f"M{top}"
        out.append({**m, "id": mid})
    return out, top


# ── 긴 발표 나눠 뽑기 (구현기록 127, 핵심메시지 S0) ─────────────────────────────
# 다시 물을 때(2번째 질문) 붙는 "버린 메시지·이미 남은 메시지" 글의 몫(토큰). 나눌지 정할 때 이만큼 비워 둔다.
# 1000 근거(설계값): 버린 것 최대 10개 × (문장 60자 + 이유 30자) + 남은 것 5개 × 60자 ≈ 1,200자.
#   est_tokens는 한글 1자 = 1토큰으로 넉넉히 세므로 실제로는 이보다 적다. 그래도 넘치면 다시 묻기만 건너뛴다(경고)
RETRY_RESERVE = 1000
# 한 번에 넣을 몫이 이보다 작으면 나눠도 뜻 있는 묶음이 안 나온다(슬라이드 한 장 + 대본 몇 문장 ≈ 300토큰) → InputTooLong(서버 413)
MIN_ROOM = 300
# 장 번호를 모르는 대본(장 없음)의 번호. 슬라이드 번호는 1부터라 겹치지 않는다
LOOSE = 0


def _pieces(body, max_tokens):
    """글을 문장(마침표·줄바꿈) 단위로 이어 붙여 조각마다 어림 토큰이 max_tokens 이하가 되게 나눈다 (구현기록 127).

    한 문장이 그래도 길면 글자 수로 자른다: est_tokens는 한글 1자 = 1토큰 + 20이라 (max_tokens − 20)자면 반드시 들어간다.
    출력: 조각 글 목록(빈 글이면 [])
    """
    sents = [x.strip() for x in re.split(r"(?<=[.!?。])\s+|\n+", body or "") if x.strip()]
    width = max(1, max_tokens - 20)
    out, cur = [], ""
    for s in sents:
        for i in range(0, len(s), width) if llm.est_tokens(s) > max_tokens else [None]:
            part = s if i is None else s[i:i + width]
            joined = (cur + " " + part).strip()
            if cur and llm.est_tokens(joined) > max_tokens:
                out.append(cur)
                joined = part
            cur = joined
    if cur:
        out.append(cur)
    return out


# ── 제안서·RFP 함께 보기 (팀 요청 11/30: 자료 올리기 화면의 핵심 메시지를 발표 자료·RFP·제안서로) ─────────────
# 역할(사용자 결정 11/30): 제안서 = 메시지 근거(슬라이드·대본처럼 인용 확인 대상), RFP = 참고만(평가위원이 무엇을 보는지).
#   '꼭 전달할 메시지'는 우리가 말할 주장이라 근거는 우리 문서여야 한다. RFP 문장을 인용한 후보는 _check에서
#   "근거 구절이 … 없음"으로 버려진다(RFP는 확인용 자료에 넣지 않으므로). RFP만 있으면 server가 400(우리 주장이 없음)
PROPOSAL_BASE = 1000     # 제안서 조각 번호 = 1000 + i. 슬라이드 번호(1~)·장 없음(0)과 겹치지 않게. 결과에서는 slide None + section i
PROPOSAL_PIECE = 600     # 제안서 한 조각의 어림 토큰[설계값]: 슬라이드 한 장(글자+대본)과 비슷한 크기라야 support(낱말 비율)가 같은 뜻
RFP_REF_TOKENS = 1500    # RFP 참고 글 몫[설계값]: 배점표 항목이면 보통 수백 토큰, 못 읽으면 RFP 앞부분을 이만큼만
SYSTEM_DOCS = """
[제안서 N] 조각이 있으면 슬라이드처럼 메시지 근거로 쓴다. 그 조각에서 고른 메시지의 slide는 머리 줄의 번호 N을 그대로 쓴다.
[참고: RFP] 글은 평가위원이 무엇을 중요하게 보는지 알려 주는 참고다. 거기서 quote를 가져오지 않는다. RFP 배점이 큰 항목에 답하는 우리 주장을 먼저 고른다."""


def _proposal_parts(proposal):
    """제안서 글을 [제안서 N] 조각들로. 출력: [(번호 = PROPOSAL_BASE + i, 머리 줄, 본문)], 확인용 [{n, text}]"""
    pieces = _pieces(proposal or "", PROPOSAL_PIECE)
    parts = [(PROPOSAL_BASE + i, f"[제안서 {PROPOSAL_BASE + i}]", b) for i, b in enumerate(pieces, 1)]
    return parts, [{"n": k, "text": b} for k, _, b in parts]


def _rfp_reference(rfp):
    """RFP를 짧은 참고 글로: 배점표를 코드로 읽으면 항목·배점 줄, 못 읽으면 RFP 앞부분을 RFP_REF_TOKENS만큼. 없으면 ""."""
    if not (rfp or "").strip():
        return ""
    from . import strategy  # 배점표 읽기(LLM 안 씀). 맨 위에서 부르면 strategy → messages 순환 우려가 있어 여기서
    try:
        items = [x for x in strategy.score_table(rfp).get("items") or [] if x.get("name")]
    except Exception:  # 배점표 읽기가 실패해도 추출은 계속(참고일 뿐)
        items = []
    if items:
        body = "평가 항목(배점): " + " / ".join(f"{x['name']}({x['points']}점)" if x.get("points") else x["name"] for x in items)
    else:
        body = (_pieces(rfp, RFP_REF_TOKENS) or [""])[0]
    return f"[참고: RFP — 인용하지 않음]\n{body}"


def _arrange(slides, script, warn):
    """슬라이드·대본을 LLM에 넣을 장 조각과 확인용 자료로 정리한다 (구현기록 127, 핵심메시지 S0 ④).

    왜: 예전 extract는 슬라이드 번호가 있는 대본만 넣어서, [슬라이드 N] 표시가 없는 대본(script_by_slide의 0번)·
        발표 자료에 없는 번호의 대본·슬라이드 없이 대본만 있는 경우가 말없이 빠졌다(대본만 있으면 빈 입력으로 물음).
    방법: 그런 대본은 모두 "장 없음"(번호 LOOSE=0) 한 덩어리로 넣고 경고를 남긴다. 그 덩어리에서 고른 메시지는 slide 0.
    출력: (parts, ev_slides, by)
      - parts: [(번호, 머리 줄, 본문)] — 머리 줄 + 본문이 한 장의 LLM 입력(나눌 때 본문만 쪼갬)
      - ev_slides: _check에 넘길 슬라이드 목록. 장 없음이 있으면 {n: 0, text: ""}를 덧붙여 _check가 근거 구절을
        그 덩어리에서도 찾고(번호 고치기) 낱말 비율을 그 덩어리로 재게 한다(_check는 고치지 않음)
      - by: {번호: 대본} — 슬라이드 번호 대본 + 장 없음(0)
    """
    raw = script_by_slide(script)
    nums = {s["n"] for s in slides}
    by = {k: v for k, v in raw.items() if k in nums}
    loose_keys = sorted(k for k in raw if k not in nums)
    loose = " ".join(raw[k] for k in loose_keys).strip()
    if loose:
        if not slides:
            warn.append("슬라이드 없이 대본만 있어 대본을 장 없이 넣었습니다(대본에서 뽑은 메시지의 장 번호는 0)")
        elif loose_keys == [0] and len(raw) == 1:
            warn.append("대본에 [슬라이드 N] 표시가 없어 대본을 장 없이 넣었습니다(대본에서 뽑은 메시지의 장 번호는 0)")
        else:
            bits = []
            if 0 in loose_keys:
                bits.append(f"첫 [슬라이드 N] 표시 앞 글 {len(raw[0])}자")
            orphan = [k for k in loose_keys if k]
            if orphan:
                bits.append("발표 자료에 없는 장 번호 " + "·".join(map(str, orphan)) + "의 대본")
            warn.append("대본 중 " + ", ".join(bits) + "을 장 없이 넣었습니다(장 번호 0)")
        by[LOOSE] = loose
    parts = [(s["n"], f"[슬라이드 {s['n']}]", f"{s['text']}\n(대본) {by.get(s['n'], '')}") for s in slides]
    ev_slides = list(slides)
    if loose:
        parts.append((LOOSE, "[대본 · 장 없음] (장 번호를 모르는 대본. 여기서 고른 메시지는 slide를 0으로)", loose))
        ev_slides.append({"n": LOOSE, "text": ""})
    return parts, ev_slides, by


def _group(parts, room):
    """장 조각을 차례대로 묶음마다 어림 토큰이 room 이하가 되게 묶는다. 한 장이 room보다 길면 그 장 본문을 _pieces로 쪼개
    "(나눔 i/m)"를 붙인다. 출력: [[(번호, 입력 글)]]. 장 순서는 그대로(앞 장 → 뒤 장)."""
    texts = []
    for k, head, body in parts:
        whole = f"{head}\n{body}"
        if llm.est_tokens(whole) <= room:
            texts.append((k, whole))
            continue
        bits = _pieces(body, room - llm.est_tokens(head) - 20)  # 20 = "(나눔 i/m)" 몫
        texts += [(k, f"{head} (나눔 {i}/{len(bits)})\n{b}") for i, b in enumerate(bits, 1)]
    groups, cur, used = [], [], 0
    for k, t in texts:
        need = llm.est_tokens(t) + 2  # 2 = 장 사이 빈 줄
        if cur and used + need > room:
            groups.append(cur)
            cur, used = [], 0
        cur.append((k, t))
        used += need
    if cur:
        groups.append(cur)
    return groups


# ── 지어낸 숫자·기한 거르기 (구현기록 128, 핵심메시지 S6 ①) ─────────────────────
# 날짜 꼴 기한: "6월까지", "3분기 안에". crosscheck의 UNITS에는 '월'·'분기'가 없어(넣으면 발표 숫자 대조 check_numbers까지
# 바뀜) 여기서만 따로 읽는다. "월요일"은 요일이라 뺌. 1~12월·1~4분기만 기한으로 본다
DEADLINE_RE = re.compile(r"(?<![\d.])(\d{1,2})\s*(월(?!\s*요)|분기)")
# 근거 쪽 범위 "3~4개월"·"3-4개월": numbers_in은 단위가 붙은 뒤 숫자(4개월)만 읽어, 메시지의 "3개월"을 지어낸 것으로
# 잘못 볼 수 있다 → 범위 앞 숫자도 같은 단위로 읽는다 (crosscheck 고치지 않고 여기서만)
# 배율(만·억·천)도 같이 읽는다 (PR #126 리뷰 1·3, 구현기록 167): "3~4억 원"의 앞 3은 3억이다. 예전엔 배율을 빼고 3원으로 읽어
# "운영비 3억 원"을 지어낸 숫자로 버리고 "운영비 3원"은 통과시켰다.
# 그런데 뒤 배율을 무조건 붙이면 "5,000~1만 원"의 앞을 5,000만 원으로 읽는다(리뷰 3, 지원 11/30 17:12). 범위는 앞 ≤ 뒤라서
# 앞에 붙일 배율 후보(뒤 배율 → 그보다 작은 만 → 1) 중 앞 값이 뒤 값을 넘지 않는 가장 큰 것을 쓴다:
#   "3~4억" → 3억, "5,000~1만" → 5,000, "9,000~1억" → 9,000만(관용 표기), "10~20만" → 10만
# 앞에 배율이 직접 붙었으면("3억~4억 원") 그것을 쓴다. 그룹: 1 앞 숫자, 2 앞 배율, 3 뒤 숫자, 4 뒤 배율, 5 단위
RANGE_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*([만억천]?)\s*[~∼〜\-–]\s*(?=(\d[\d,]*(?:\.\d+)?)\s*([만억천]?)\s*("
                      + crosscheck.UNIT_RE + r"))")
RANGE_MULT = {"만": 1e4, "억": 1e8, "천": 1e3}  # crosscheck._scan의 아라비아 숫자 배율과 같은 값


def _range_front(m):
    """RANGE_RE 한 건의 앞 숫자 값 (배율 포함). 규칙은 RANGE_RE 위 주석."""
    num = lambda t: float(t.replace(",", ""))  # noqa: E731
    front, back = num(m.group(1)), num(m.group(3)) * RANGE_MULT.get(m.group(4), 1)
    if m.group(2):
        return front * RANGE_MULT[m.group(2)]
    big = RANGE_MULT.get(m.group(4), 1)
    for mult in sorted({big, 1e4 if big > 1e4 else 1, 1}, reverse=True):
        if front * mult <= back:
            return front * mult
    return front


def _deadlines(text):
    """날짜 꼴 기한 [(값, "월"/"분기", 조각)]. 13월·5분기처럼 날짜가 될 수 없는 값은 뺀다."""
    out = []
    for m in DEADLINE_RE.finditer(text or ""):
        v, u = int(m.group(1)), m.group(2)
        if (u == "월" and 1 <= v <= 12) or (u == "분기" and 1 <= v <= 4):
            out.append((float(v), u, m.group(0)))
    return out


def made_up_numbers(message, evidence):
    """메시지의 '숫자 + 단위'·기한 중 근거 장(슬라이드 글자 + 그 장 대본)에 같은 값·단위가 없는 것의 원문 조각 목록 (구현기록 128).

    왜: 70% 낱말 비율(support)과 근거 구절 확인으로는 지어낸 숫자를 못 거른다(빈틈 ④). 지시문 좋은 예의 "착수 3개월 안에"
        같은 기한이 자료에 없는데 메시지에 붙어 나오는 일이 있다(핵심메시지 S6, 0.73 통과 사례).
    방법: crosscheck.numbers_at으로 메시지 숫자를 읽고(단위 묶기 퍼센트=%·달=개월·통=건, 한자어·고유어 수 "삼 개월"·"여섯 달",
        어림수 "수십" 건너뜀 — check_numbers와 같은 규칙), 근거 장을 numbers_in + 범위 앞 숫자(RANGE_RE)로 읽어 비교한다.
        - 같은 값 = 정확히 같음. 메시지가 어림 표시("약 60%", "300통 정도")면 crosscheck.APPROX_TOL(±5%) 안이면 같음
        - 값 1("한 곳")·100%·곳·개(llm.ENUM_UNITS)는 보지 않는다. judge_messages의 숫자 확인(_missing_numbers)과 같은 이유:
          "하나의"·"모든"·"세 곳(전화·누리집·메신저)"처럼 숫자 없이 쓰는 게 보통이라 오탐이 난다(구현기록 114)
        - 날짜 꼴 기한("6월까지", "3분기")은 _deadlines로 따로 같은 방식
    한계: "1년 안에"(값 1)는 보지 않아 지어낸 1년은 놓친다. 날짜를 한글로 쓴 "유월"·"상반기"·"연내"는 못 읽는다.
    """
    # "3분기"를 crosscheck가 "3분"(시간)으로도 읽지 않게 분기만 가려서 넘긴다(분기는 _deadlines가 읽음)
    hide = lambda t: re.sub(r"분기", "□기", t or "")  # noqa: E731
    want = [(v, u, f, a) for v, u, f, a, _ in crosscheck.numbers_at(hide(message))
            if v != 1 and not (u == "%" and v == 100) and u not in llm.ENUM_UNITS]
    want += [(v, u, f, False) for v, u, f in _deadlines(message)]
    if not want:
        return []
    have = [(v, u) for v, u, _ in crosscheck.numbers_in(hide(evidence))]
    have += [(_range_front(m), crosscheck.UNITS[m.group(5)]) for m in RANGE_RE.finditer(evidence or "")]
    have += [(v, u) for v, u, _ in _deadlines(evidence)]
    out = []
    for v, u, frag, approx in want:
        tol = (lambda hv: abs(hv) * crosscheck.APPROX_TOL) if approx else (lambda hv: 1e-6)
        if not any(hu == u and abs(hv - v) <= tol(hv) for hv, hu in have):
            out.append(frag.strip())
    return out


def _check_numbers(kept, start, slides, by, dropped):
    """kept[start:](이번 질문에서 새로 남은 메시지) 중 지어낸 숫자·기한이 있는 것을 dropped로 옮긴다 (구현기록 128).

    _check(근거 구절·겹침·낱말 비율) 바로 뒤에 부른다. 그래야 다시 물을 때 이 이유("자료에 없는 숫자 …")도 LLM에 알려 준다.
    근거 장 = _check가 정한 slide의 글자 + 그 장 대본(support와 같은 범위). 장 없음(0)이면 장 없는 대본 전체.
    """
    keep = kept[:start]
    for m in kept[start:]:
        ev = next((s["text"] for s in slides if s["n"] == m["slide"]), "") + " " + by.get(m["slide"], "")
        bad = made_up_numbers(m["text"], ev)
        if bad:
            dropped.append({**m, "reason": "자료에 없는 숫자 " + ", ".join(bad)})
        else:
            keep.append(m)
    kept[:] = keep


_SEED_DEFAULT = object()  # extract(seed=…)를 안 주면 llm.SEED를 쓴다는 표시(None은 "시드 없음"이라 따로 둠)


def extract(slides, script, n=(3, 5), warn=None, seed=_SEED_DEFAULT, proposal="", rfp=""):
    """발표 자료·스크립트(·제안서)에서 꼭 전달할 메시지를 n[0]~n[1]개 뽑는다.

    proposal·rfp(11/30 추가, 둘 다 없으면 예전과 같은 입력·같은 호출):
      - proposal 제안서 글: [제안서 N] 조각으로 슬라이드 뒤에 붙여 근거로 쓴다. 고른 메시지는 slide None, doc "제안서", section i
      - rfp RFP 글: 배점표 항목(또는 앞부분)을 [참고: RFP]로 맨 앞에만. 확인용 자료에 넣지 않아 RFP 인용 후보는 버려진다

    입력: 슬라이드 [{n, text}], 스크립트 전체, 개수 범위(기본 3~5), warn(경고를 쌓을 리스트, None이면 새로 만듦)
          seed 1번째 질문 시드(안 주면 llm.SEED, None이면 시드 없음). 다회 추출(extract_multi, 구현기록 158)이 회차마다 바꿔 넘긴다
    출력: {messages: [{text, slide, quote, why, source="자동 추출", support}], dropped: [버린 것 + reason], model, warn}

    AI는 묶음마다 최대 2번 묻는다(다수결 아님).
    1번째: temperature 0.2, 시드 llm.SEED(기본 7). 답을 _check로 확인(근거 구절이 원문에 있나, 앞 메시지와 겹치나, 근거 슬라이드 비율 70% 이상인가)
           그다음 _check_numbers: 메시지의 숫자·기한이 근거 장에 없으면 버림(구현기록 128)
    2번째: 남은 메시지가 n[0]개보다 적을 때만. 버린 메시지와 이유, 이미 남은 메시지를 알려 주고 temperature 0.4, 시드 SEED+1로 더 고르게 한다
    시드(결정기록 34, 구현기록 125): 같은 자료로 다시 누르면 같은 후보가 나오게. 예전엔 "질문 만들기는 다양해야 한다"며 시드를 안 줬다(구현기록 98)
      — 사용자가 "누를 때마다 메시지가 다르다"를 문제로 보고 고정하기로 함. 다시 물을 때 시드를 바꾸는 것은 같은 답 반복을 피하려는 것.
      LLM_SEED=off면 예전처럼 시드 없음. OpenAI 시드는 "최대한 같게"(보장 아님), Ollama는 같은 기계·모델·설정에서 같음
    그래도 모자라면 모자란 대로 돌려준다(지어낸 메시지로 채우지 않음).

    긴 발표 나눠 뽑기 (구현기록 127, 핵심메시지 S0)
    - 왜: Ollama(입력 한도 8,192토큰)에서 15~20분·20~30장 발표는 입력이 한도를 넘어 call_llm이 InputTooLong을 냈고,
          추출·API가 잡지 않아 HTTP 500이 됐다. 배포 OpenAI(128k)는 해당 없음
    - 방법: 입력 어림(est_tokens)이 room(= budget(1200, SYSTEM) − RETRY_RESERVE)을 넘을 때만 장 순서대로 묶음을 나눈다.
      한 묶음에 들어가면 예전과 같은 입력·같은 호출(OpenAI 경로는 그대로). 나누면 묶음마다
        · 개수 범위를 (⌈n[0]/k⌉, ⌈n[1]/k⌉)로(k = 묶음 수) — 한 묶음이 n[1]개를 다 채워 뒤 장이 밀리지 않게
        · 시드 규칙은 같다(1번째 SEED, 다시 물을 때 SEED+1). 같은 자료면 같은 묶음 → 같은 후보
        · 기존 _check·_check_numbers를 그대로. kept를 묶음끼리 함께 써서 다른 묶음의 메시지와 거의 같으면 _similar로 버린다
      합칠 때는 묶음을 돌아가며 하나씩(묶음1의 1번째, 묶음2의 1번째, …) n[1]개까지 — 앞 장만 남지 않게. 묶음이 하나면 kept[:n[1]]과 같다
    - 경고(warn): 나눴을 때 "발표 자료가 길어 k묶음으로 나눠서 뽑았습니다", 다시 묻기가 한도를 넘어 건너뛸 때, 장 없는 대본을 넣을 때
    - 실패: 한 번에 넣을 몫이 MIN_ROOM보다 작으면(모델 한도가 너무 작음) 또는 모든 묶음이 InputTooLong이면 InputTooLong을 올린다
      (서버가 413으로). 그 밖의 call_llm 예외(연결 오류 등)는 그대로 올라간다
    """
    warn = [] if warn is None else warn
    base_seed = llm.SEED if seed is _SEED_DEFAULT else seed
    # ── 1) 슬라이드마다 "글자 + 그 슬라이드 대본"을 묶어 LLM 입력 조각을 만든다. 장 없는 대본은 장 없음(0)으로 (④)
    parts, ev_slides, by = _arrange(slides, script, warn)
    p_parts, p_ev = _proposal_parts(proposal)
    parts, ev_slides = parts + p_parts, ev_slides + p_ev
    ref = _rfp_reference(rfp)
    system = SYSTEM + SYSTEM_DOCS if (p_parts or ref) else SYSTEM  # 제안서·RFP가 없으면 예전과 같은 프롬프트
    room = llm.budget(1200, system) - RETRY_RESERVE
    # 묶음마다 맨 앞에 붙는 머리: 개수 + (있으면) RFP 참고. 나눠 뽑을 때도 묶음마다 같은 참고를 본다
    head = lambda a, b: f"메시지 개수: {a}~{b}개\n\n" + (ref + "\n\n" if ref else "")  # noqa: E731
    whole = head(*n) + "\n\n".join(f"{h}\n{b}" for _, h, b in parts)
    if llm.est_tokens(whole) <= room:
        groups = [[(k, f"{h}\n{b}") for k, h, b in parts]]  # 예전과 같은 입력(나누지 않음)
    else:
        if room - llm.est_tokens(head(99, 99)) - 60 < MIN_ROOM:  # 60 = 묶음 안내 줄 몫
            raise llm.InputTooLong(f"발표 자료가 길어 메시지를 뽑지 못했습니다 (모델 입력 한도 {llm.CTX_TOKENS}토큰이 너무 작음)")
        groups = _group(parts, room - llm.est_tokens(head(99, 99)) - 60)
        warn.append(f"발표 자료가 길어 {len(groups)}묶음으로 나눠서 뽑았습니다 (입력 약 {llm.est_tokens(whole)}토큰 > 한 번에 {room}토큰)")
    k = len(groups)
    lo, hi = (n if k == 1 else (-(-n[0] // k), -(-n[1] // k)))  # 올림 나눗셈
    kept, dropped, segs, failed = [], [], [], 0
    for gi, g in enumerate(groups):
        base = head(lo, hi)
        if k > 1:
            ks = [x for x, _ in g]
            base += f"(발표 자료가 길어 나눈 묶음 {gi + 1}/{k}: 장 {min(ks)}~{max(ks)}. 이 묶음 안의 내용만 보고 고른다)\n\n"
        base += "\n\n".join(t for _, t in g)
        start, d0 = len(kept), len(dropped)
        for attempt in range(2):  # 남은 메시지가 모자라면 버린 이유를 알려 주고 한 번 더 묻는다
            user = base
            if attempt:
                user += "\n\n앞서 낸 것 중 이런 이유로 버린 메시지가 있다. 같은 실수를 하지 말고, 이미 남은 메시지와 다른 것을 더 골라라:\n" + \
                    "\n".join(f"- {d.get('text')} ({d['reason']})" for d in dropped[d0:]) + \
                    "\n이미 남은 메시지:\n" + "\n".join(f"- {x['text']}" for x in kept)
            sd = None if base_seed is None else base_seed + attempt  # 1번째 7, 다시 물을 때 8 (결정기록 34) — 묶음마다 같은 규칙
            try:
                out = llm.call_llm(system, user, SCHEMA, temperature=0.2 if not attempt else 0.4, out_tokens=1200, warn=warn, seed=sd)
            except llm.InputTooLong as e:
                # 어림으로 묶음을 만들었으니 1번째는 넘지 않아야 한다. 넘으면 그 묶음을 건너뛰고(다시 묻기면 그것만) 경고 (구현기록 127)
                what = f"묶음 {gi + 1}/{k}의 다시 묻기" if attempt else f"묶음 {gi + 1}/{k}"
                warn.append(f"{what}를 건너뜀: 입력이 한도를 넘음 ({e})")
                failed += not attempt
                break
            m0 = len(kept)
            _check(out.get("messages", []), ev_slides, by, kept, dropped)
            _check_numbers(kept, m0, ev_slides, by, dropped)  # 지어낸 숫자·기한 거르기 (구현기록 128)
            if len(kept) - start >= lo:
                break
        segs.append(kept[start:])
    if failed == k:
        raise llm.InputTooLong("발표 자료가 길어 메시지를 뽑지 못했습니다 (나눈 묶음 모두 입력 한도를 넘음)")
    # ── 합치기: 묶음을 돌아가며 하나씩 n[1]개까지 (묶음 하나면 kept[:n[1]]과 같음)
    merged = []
    for i in range(max((len(s) for s in segs), default=0)):
        merged += [s[i] for s in segs if i < len(s)]
    return {"messages": [_doc_label(m) for m in merged[: n[1]]], "dropped": [_doc_label(d) for d in dropped],
            "model": llm.LLM_MODEL, "warn": warn}


def _doc_label(m):
    """제안서 조각(번호 ≥ PROPOSAL_BASE)에서 나온 메시지는 slide None + doc "제안서" + section i로 바꾼다.
    slide는 화면·리포트에서 '발표 자료 몇 장'으로 읽히므로 제안서 조각 번호를 그대로 두면 안 된다(백엔드 slide는 Integer, null 허용)."""
    k = m.get("slide")
    if isinstance(k, int) and k >= PROPOSAL_BASE:
        return {**m, "slide": None, "doc": "제안서", "section": k - PROPOSAL_BASE}
    return m


# ── 다회 추출 집계 (핵심메시지 S5, 구현기록 158) ─────────────────────────────
MULTI_RUNS = 5        # 기본 회차 수. 설계(S5) "시드를 바꿔 5회"
MULTI_MIN = 2         # 채택 최소 횟수. 설계(S5) "5번 중 2번 이상" — 근거는 자기일관성(다수결) 방법을 빌린 설계값, S4 안정성 시험으로 확인할 것
MULTI_SEED_STEP = 10  # 회차마다 시드를 이만큼 띄운다: 7(·8), 17(·18), 27(·28)… — 한 회차 안의 다시 묻기 시드(+1)와 겹치지 않게


def extract_multi(slides, script, runs=MULTI_RUNS, min_count=MULTI_MIN, n=(3, 5), warn=None, proposal="", rfp=""):
    """시드를 바꿔 runs번 뽑고, 비슷한 메시지를 묶어 min_count번 이상 나온 묶음만 남긴다. 나온 횟수 = 신뢰도.

    왜(S5): 시드를 고정해도(결정기록 34) 결과가 그 시드 하나에 기대는지 모른다. 여러 번 뽑아 자주 나온 메시지만 남기면
        우연히 한 번 나온 후보(과장·엉뚱한 장)가 걸러지고, 나온 횟수를 사용자에게 "몇 번 중 몇 번"으로 보여 줄 수 있다.
        교집합 쪽이라 개수는 줄 수 있다 — 개수 문제는 S3(스크립트 넣기·70% 기준)로 따로 푼다.
    입력: extract와 같음 + runs 회차 수(기본 5), min_count 채택 최소 횟수(기본 2)
    방법:
      1. 회차 k(0부터)마다 extract(seed = llm.SEED + MULTI_SEED_STEP × k). 회차 안의 확인(_check·_check_numbers)은 그대로라
         모든 후보는 이미 근거 구절이 원문에 있고 낱말 70%·숫자 확인을 통과한 것. LLM_SEED=off면 모든 회차 시드 없음
      2. 묶기: 앞 회차부터 메시지를 차례로 보며, 이미 있는 묶음의 어느 메시지와 _similar(Dice > 0.75, 또는 같은 숫자 + Dice ≥ 0.45)면 그 묶음에 넣고
         아니면 새 묶음. 같은 회차가 한 묶음에 두 번 넣어도 횟수는 회차 수로 센다(임베딩 모델은 없음 — 설계대로 _similar로 시작)
      3. 채택: 나온 회차 수 ≥ min_count 이고 대표 문장의 근거 구절이 발표 자료·대본에 있는 묶음(인용 확인을 한 번 더 — S5 조건)
         대표 = 낱말 비율(support)이 가장 높은 것, 같으면 먼저 나온 것
      4. 순서: 나온 횟수 많은 순, 같으면 처음 나온 회차·순서. 최대 n[1]개
    출력: {messages: [대표 + count(나온 회차 수)·runs·confidence(count/runs)·variants(같은 묶음의 다른 문장, 최대 3)],
           dropped: [횟수 모자란 묶음 대표 + reason], model, warn, runs, min_count, seeds}
    비용: LLM 호출이 runs배(회차마다 1~2번). /messages/auto?runs=5는 분석 lock 안에서 돌아 그동안 분석이 기다린다 → 기본 1회
    """
    warn = [] if warn is None else warn
    base = llm.SEED
    seeds = [None if base is None else base + MULTI_SEED_STEP * k for k in range(runs)]
    clusters = []  # [{"members": [(회차, 순서, 메시지)], "runs": {회차}}]
    for k, sd in enumerate(seeds):
        w = []
        r = extract(slides, script, n=n, warn=w, seed=sd, proposal=proposal, rfp=rfp)
        for x in w:  # 같은 경고(나눠 뽑음 등)는 회차마다 나오므로 한 번만
            if x not in warn:
                warn.append(x)
        for j, m in enumerate(r["messages"]):
            c = next((c for c in clusters if any(_similar(m["text"], o["text"]) for _, _, o in c["members"])), None)
            if c is None:
                c = {"members": [], "runs": set()}
                clusters.append(c)
            c["members"].append((k, j, m))
            c["runs"].add(k)
    # 제안서도 근거 자료다(11/30) — 빼면 제안서에서 고른 메시지가 다회 집계에서 "근거 없음"으로 버려진다
    anywhere = " ".join(s["text"] for s in slides) + " " + (script or "") + " " + (proposal or "")
    kept, dropped = [], []
    for c in clusters:
        k0, j0, _ = c["members"][0]
        rep = max(c["members"], key=lambda x: (x[2].get("support") or 0, -x[0], -x[1]))[2]
        cnt = len(c["runs"])
        row = {**rep, "count": cnt, "runs": runs, "confidence": round(cnt / runs, 2),
               "variants": list(dict.fromkeys(o["text"] for _, _, o in c["members"] if o["text"] != rep["text"]))[:3]}
        if cnt < min_count:
            dropped.append({**row, "reason": f"{runs}번 중 {cnt}번만 나옴(기준 {min_count}번)"})
        elif not quote_in(rep.get("quote", ""), anywhere):
            dropped.append({**row, "reason": "근거 구절이 슬라이드·스크립트에 없음(다회 집계 확인)"})
        else:
            kept.append(((-cnt, k0, j0), row))
    kept.sort(key=lambda x: x[0])
    return {"messages": [r for _, r in kept][: n[1]], "dropped": dropped, "model": llm.LLM_MODEL, "warn": warn,
            "runs": runs, "min_count": min_count, "seeds": seeds}


def quote_in(q, text):
    """근거 구절이 원문에 있나. 모델이 슬라이드의 여러 줄을 쉼표·마침표로 이어 붙이는 일이 많아서,
    통째로 없으면 조각(쉼표·마침표·줄바꿈 기준)마다 확인한다. 조각 하나라도 없으면 지어낸 것으로 본다.

    입력: 구절, 원문 / 출력: True·False
    조각이 2개 이상이고 가장 긴 조각이 6글자 이상일 때만 조각 확인을 한다(짧은 조각은 우연히 맞으므로).
    예: "6개월, 세 단계로 운영합니다. 착수보고 …" → 줄마다 원문에 있어 True / "…12개월 안에 완료" → False (구현기록 33)
    """
    if llm.in_text(q, text, min_len=6):
        return True
    parts = [x.strip() for x in re.split(r"[.,\n]", q or "") if x.strip()]
    if len(parts) < 2 or max(len(x) for x in parts) < 6:
        return False
    hay = llm.norm(text)
    return all(llm.norm(x) in hay for x in parts)


def _check(cands, slides, by, kept, dropped):
    """LLM이 낸 메시지 후보를 하나씩 확인해 kept(남김)나 dropped(버림, 이유 포함)에 넣는다. 리스트를 그 자리에서 고친다.

    확인 순서
    1. 근거 구절이 슬라이드·스크립트 어디에도 없으면 버림 (지어낸 메시지)
    2. 구절이 LLM이 말한 슬라이드에 없으면 구절이 실제로 있는 슬라이드로 번호를 고침
    3. 이미 남은 메시지와 거의 같으면 버림 (_similar)
    4. 메시지 낱말의 근거 슬라이드 비율(support)이 MIN_SUPPORT(0.7) 미만이면 버림 (여러 슬라이드 섞임, 구현기록 33)
    """
    for m in cands:
        k = m.get("slide")
        here = next((s["text"] for s in slides if s["n"] == k), "") + " " + by.get(k, "")
        anywhere = " ".join(s["text"] for s in slides) + " " + " ".join(by.values())
        q = m.get("quote", "")
        if not quote_in(q, anywhere):
            dropped.append({**m, "reason": "근거 구절이 슬라이드·스크립트에 없음"})
            continue
        if not quote_in(q, here):
            m["slide"] = next((s["n"] for s in slides if quote_in(q, s["text"] + " " + by.get(s["n"], ""))), k)
        if any(_similar(m["text"], x["text"]) for x in kept):
            dropped.append({**m, "reason": "앞 메시지와 거의 같음"})
            continue
        slide_text = next((s["text"] for s in slides if s["n"] == m["slide"]), "") + " " + by.get(m["slide"], "")
        sup = support(m["text"], slide_text)
        if sup < MIN_SUPPORT:
            dropped.append({**m, "reason": f"메시지 낱말이 근거 슬라이드에 {sup:.0%}만 있음(여러 슬라이드를 섞었을 수 있음)"})
            continue
        kept.append({"text": m["text"].strip(), "slide": m["slide"], "quote": q, "why": m.get("why", ""),
                     "source": "자동 추출", "support": round(sup, 2)})


SAME_NUM_DICE = 0.45  # 숫자가 같을 때 같은 메시지로 볼 글자 겹침 하한 [설계값, 아래 사례로 정함]


def _similar(a, b):
    """두 메시지가 같은 메시지인가.

    ① 글자 두 개씩 겹침(Dice 계수)이 0.75 초과(근거 기록 없음, 설계값), 또는
    ② 숫자가 있고 짧은 쪽의 숫자(값·단위)가 모두 긴 쪽에 있으며 Dice ≥ SAME_NUM_DICE(0.45)
    왜 ②: 11/30 같은 시드 재실행 시험(가상 한빛시, gpt-6-luna)에서 "정답률 90% 이상인 항목만 전체 부서로 확대합니다" /
      "정답률 90% 이상인 항목만 확대하고 미달 항목은 고쳐 다시 평가합니다"(Dice 0.54)가 다회 추출 결과에 둘 다 남았다.
      같은 숫자를 가진 같은 약속은 표현이 길어지면 Dice가 0.5 안팎으로 떨어진다(370통 두 표현 0.52·0.60).
      0.45 아래로는 숫자만 같고 다른 메시지("하루 370통이 줄어듭니다" / "상담사 2명이 하루 370통을 검토합니다" 0.39)라 나누는 선으로 둠.
    ③ 두 메시지 모두 숫자가 있는데 한쪽 숫자가 다른 쪽에 다 들어 있지 않으면(90% vs 80%) ①이어도 다른 메시지 — 숫자가 다른 약속을
      하나로 묶으면 다회 추출이 틀린 숫자를 대표로 고를 수 있어서
    다회 추출 묶기와 한 회차 안의 "앞 메시지와 거의 같음" 거르기가 같이 쓴다 (구현기록 169)
    """
    from .script import _dice, _norm
    d = _dice(_norm(a), _norm(b))
    na = {(round(v, 6), u) for v, u, _ in crosscheck.numbers_in(a)}
    nb = {(round(v, 6), u) for v, u, _ in crosscheck.numbers_in(b)}
    if na and nb:
        small, big = (na, nb) if len(na) <= len(nb) else (nb, na)
        if not small <= big:
            return False
        return d >= SAME_NUM_DICE
    return d > 0.75
