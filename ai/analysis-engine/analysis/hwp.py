"""한글(hwp·hwpx) 파일에서 본문 글자를 뽑는다 — RFP·제안서 올리기(/api/extract)용 (구현기록 189).

왜: 공공 사업 RFP(공고문·제안요청서·과업지시서)는 대부분 한글 파일이다. 예전엔 /api/extract가 hwp·hwpx를 400으로 막아
    사용자가 한글에서 PDF·docx로 다시 저장해야 했다(12/1 인서 문의 "엔진에서 hwp 읽을 수 있나", 사용자 "파일 형태 제한이 있으면 안 좋다").
출력 모양은 messages.docx_text와 같다: 문단마다 한 줄, 표는 한 행의 칸 글자를 " | "로 이어 한 줄
    → RFP의 평가항목·배점 표가 docx와 같은 모양으로 남아 숫자 대조·전략·질문 재료가 똑같이 쓴다.

두 형식
- hwpx(2014~, 한글 2022 기본 저장): zip 안 XML(Contents/section0.xml …). docx처럼 파이썬 기본 XML 해석기로 읽는다(새 라이브러리 없음)
- hwp(5.0, 2002~): 바이너리. 한컴이 공개한 "한글 문서 파일 형식 5.0" 규격대로 읽는다
    OLE 복합 파일(olefile, BSD-2) 안 BodyText/Section0… 스트림 → (압축이면) zlib raw deflate 풀기 → 레코드를 차례로 읽어
    문단 글자(HWPTAG_PARA_TEXT, UTF-16LE)에서 제어 문자를 빼고 이어 붙인다.
    pyhwp는 AGPL이라 쓰지 않았다(우리 코드 전체 공개 의무가 생김). olefile은 순수 파이썬 파일 하나라 이미지 크기 영향이 거의 없다.
못 읽는 것(ValueError, 화면에 그대로 보여도 되는 문장): 암호 문서, 배포용 문서(본문이 암호화된 ViewText에만 있음), 깨진 파일,
    예전 형식(hwp 3.0 이하). 그림 속 글자·수식은 글자가 아니라 빠진다.
"""
import io
import re
import struct
import zipfile
import zlib

from .document_limits import DocumentArchive, check_pages

# 풀었을 때 크기 한도 — docx와 같은 50MB(messages.DOCX_MAX_XML). 압축을 풀면 수백 배로 커지는 파일(zip bomb)을 막는다.
# 300쪽 RFP도 본문은 보통 수 MB 안(시험: 한컴 규격서 hwp 342KB → 본문 1.4MB)
MAX_UNPACKED = 50 * 1024 * 1024

# ── hwp 5.0 ────────────────────────────────────────────────────────
# 레코드 태그 (규격 4.1, HWPTAG_BEGIN = 0x10)
TAG_PARA_HEADER = 0x10 + 50   # 문단 시작
TAG_PARA_TEXT = 0x10 + 51     # 문단 글자
TAG_CTRL_HEADER = 0x10 + 55   # 컨트롤(표·머리말·각주 …) 시작 — 앞 4바이트가 컨트롤 이름
TAG_LIST_HEADER = 0x10 + 56   # 문단 목록 시작(표의 칸 하나, 글상자 하나 …)

# 문단 글자 안 제어 문자 (규격 표 6). 0~31 중
#  - 문자 제어(크기 1): 0·10·13·24~31 → 줄바꿈(10)·문단 끝(13)·하이픈(24)·공백 종류(30·31)만 글자로 바꿈
#  - 인라인·확장 제어(크기 8 = 제어 1 + 7): 그 밖 → 8글자(16바이트)를 건너뜀. 탭(9)은 인라인 제어라 공백 하나로
CHAR_CTRL = {0, 10, 13, 24, 25, 26, 27, 28, 29, 30, 31}
CHAR_AS = {9: " ", 10: "\n", 24: "-", 30: " ", 31: " "}

# 본문으로 넣지 않는 컨트롤 — 머리말(daeh)·꼬리말(toof)·각주(  nf)·미주(  ne)·숨은 설명(tdih)·메모(memo 계열은 별도 스트림)
# docx_text도 머리글·바닥글·각주를 뺀다(본문이 아님). 이름은 파일에 거꾸로 저장된 4글자를 그대로 비교
SKIP_CTRL = {b"daeh", b"toof", b"  nf", b"  ne", b"tdih"}
CTRL_TABLE = b" lbt"   # 'tbl '을 거꾸로 저장한 것


def _records(data):
    """레코드 [(태그, 단계, 내용)]. 머리 32비트 = 태그 10비트 | 단계 10비트 | 크기 12비트, 크기가 0xFFF면 다음 4바이트가 크기."""
    out, i, n = [], 0, len(data)
    while i + 4 <= n:
        head = struct.unpack_from("<I", data, i)[0]
        i += 4
        tag, level, size = head & 0x3FF, (head >> 10) & 0x3FF, head >> 20
        if size == 0xFFF:
            if i + 4 > n:
                break
            size = struct.unpack_from("<I", data, i)[0]
            i += 4
        out.append((tag, level, data[i:i + size]))
        i += size
    return out


def _para_text(raw):
    """HWPTAG_PARA_TEXT 내용(UTF-16LE) → 글자. 제어 문자는 위 표대로 바꾸거나 건너뛴다."""
    out, i, n = [], 0, len(raw) // 2
    while i < n:
        c = struct.unpack_from("<H", raw, i * 2)[0]
        if c < 32:
            out.append(CHAR_AS.get(c, ""))
            i += 1 if c in CHAR_CTRL else 8
            continue
        out.append(chr(c))
        i += 1
    return "".join(out)


def _inflate(data):
    """본문 스트림 압축 풀기(raw deflate). 한도를 넘으면 ValueError — 다 풀기 전에 멈춘다."""
    d = zlib.decompressobj(-15)
    out = d.decompress(data, MAX_UNPACKED + 1)
    if len(out) > MAX_UNPACKED:
        raise ValueError("한글 본문이 너무 큼 (풀었을 때 50MB 초과)")
    return out


def _section_lines(recs):
    """한 구역의 레코드 → 줄 목록. 표는 행마다 " | "로, 머리말·각주 등은 뺀다.

    레코드는 단계(level)로 나무 모양이다: 문단 > 컨트롤 > 목록(표 칸) > 문단 …
    - 빼는 컨트롤을 만나면 그보다 깊은 레코드를 모두 건너뜀
    - 표 컨트롤 안의 목록 머리(칸)마다 행 번호를 읽어(목록 머리 뒤 칸 속성: 열 2바이트, 행 2바이트) 그 칸 문단 글자를 모은다
    - 표 안의 표는 바깥 칸 글자로 합친다(docx_text와 같음)
    """
    lines = []
    skip_below = None          # 이 단계보다 깊으면 건너뜀
    table_level = None         # 지금 읽는 (바깥) 표 컨트롤의 단계
    rows, cell = {}, None      # 표: {행: [칸 글자 …]}, 지금 칸 글자 조각

    def flush_table():
        nonlocal rows, cell, table_level
        for r in sorted(rows):
            cells = [" ".join(" ".join(c).split()) for c in rows[r]]
            if any(cells):
                lines.append(" | ".join(cells))
        rows, cell, table_level = {}, None, None

    for tag, level, body in recs:
        if skip_below is not None:
            if level > skip_below:
                continue
            skip_below = None
        if table_level is not None and level <= table_level:
            flush_table()
        if tag == TAG_CTRL_HEADER:
            name = body[:4]
            if name in SKIP_CTRL:
                skip_below = level
            elif name == CTRL_TABLE and table_level is None:
                table_level = level
            continue
        if tag == TAG_LIST_HEADER and table_level is not None and level == table_level + 1:
            # 목록 머리에서 칸의 행 번호를 10번째 바이트에서 읽음.
            # 규격 표 65는 "문단 수 INT16(2) + 속성 UINT32(4) = 6바이트"라 적지만, 실제 파일은 문단 수 뒤에
            # 2바이트가 더 있어 문단 수(2)+(2)+속성(4)=8바이트 뒤에 열(8~9)·행(10~11)이 옴(표 79 칸 속성, pyhwp도 같은 모양).
            # 공개 표본 noori.hwp를 이 위치로 읽으면 같은 문서의 hwpx와 글이 똑같이 나와 확인함(#177 승민 님 리뷰 2).
            row = struct.unpack_from("<H", body, 10)[0] if len(body) >= 12 else len(rows)
            cell = []
            rows.setdefault(row, []).append(cell)
            continue
        if tag == TAG_PARA_TEXT:
            text = _para_text(body).strip()
            if not text:
                continue
            if table_level is not None:
                if cell is not None:
                    cell.append(text)
            else:
                lines.extend(x.strip() for x in text.split("\n") if x.strip())
    if table_level is not None:
        flush_table()
    return lines


def _guard(kind):
    """깨진 파일에서 난 그 밖의 예외(struct.error·BadZipFile·NotImplementedError 등)를 ValueError로 바꾼다.

    왜: /api/extract는 ValueError만 400(사용자 파일 문제)으로 돌려주고 나머지는 500이 된다. 백엔드는 400을 DOCUMENT_TEXT_UNREADABLE,
    500을 ENGINE_UNAVAILABLE로 보여 줘서, 깨진 파일인데 "엔진 장애"로 보이면 안 된다.
    시험: 표본 5개를 자르기·바이트 바꾸기·덩어리 덮어쓰기로 750번 망가뜨렸을 때 처음 코드는 21번 ValueError가 아닌 예외가 남(구현기록 189)"""
    def deco(fn):
        def inner(data):
            try:
                return fn(data)
            except ValueError:
                raise
            except Exception:
                raise ValueError(f"{kind} 파일을 읽지 못함 (파일이 깨졌을 수 있음)")
        inner.__doc__, inner.__name__ = fn.__doc__, fn.__name__
        return inner
    return deco


def _src(data):
    """파일 바이트 또는 열린 파일(seek 되는 것) → 읽을 수 있는 파일 객체.
    왜: /api/extract가 300MB까지 받게 되면서(12/3 #294 한도 통일) 파일을 통째로 메모리에 올리지 않고 임시 파일 그대로 넘긴다"""
    if isinstance(data, (bytes, bytearray)):
        return io.BytesIO(data)
    data.seek(0)
    return data


@_guard("hwp")
def hwp_text(data):
    """hwp(5.0) 파일 바이트(또는 열린 파일) → 글자(문단마다 줄바꿈, 표는 한 행을 " | "로). 못 읽으면 ValueError."""
    import olefile
    if not olefile.isOleFile(_src(data)):
        raise ValueError("한글(hwp) 파일이 아님 (hwp 3.0 이하 예전 형식이면 한글에서 다시 저장해 주세요)")
    try:
        ole = olefile.OleFileIO(_src(data))
    except Exception:
        raise ValueError("hwp 파일을 열지 못함 (파일이 깨졌을 수 있음)")
    with ole:
        if not ole.exists("FileHeader"):
            raise ValueError("한글(hwp) 파일이 아님 (FileHeader 없음)")
        if ole.get_size("FileHeader") > 1024 * 1024:
            raise ValueError("한글 파일 머리말이 너무 큼")
        head = ole.openstream("FileHeader").read()
        if not head.startswith(b"HWP Document File"):
            raise ValueError("한글(hwp) 파일이 아님")
        flags = struct.unpack_from("<I", head, 36)[0] if len(head) >= 40 else 0
        if flags & 0x2:
            raise ValueError("암호가 걸린 hwp라 읽지 못함. 암호를 풀고 다시 저장해 주세요")
        if flags & 0x4:
            raise ValueError("배포용 hwp라 글자를 읽지 못함. 한글에서 '다른 이름으로 저장'으로 일반 문서나 PDF로 저장해 주세요")
        compressed = bool(flags & 0x1)
        sections = sorted((p for p in ole.listdir() if len(p) == 2 and p[0] == "BodyText" and re.fullmatch(r"Section\d+", p[1])),
                          key=lambda p: int(p[1][7:]))
        check_pages(len(sections))
        if not sections:
            raise ValueError("hwp 본문(BodyText)이 없음")
        lines, total = [], 0
        try:
            for p in sections:
                if ole.get_size(p) > MAX_UNPACKED:
                    raise ValueError("한글 본문이 너무 큼")
                raw = ole.openstream(p).read()
                body = _inflate(raw) if compressed else raw
                total += len(body)
                if total > MAX_UNPACKED:
                    raise ValueError("한글 본문이 너무 큼 (풀었을 때 50MB 초과)")
                lines += _section_lines(_records(body))
        except zlib.error:
            raise ValueError("hwp 본문을 풀지 못함 (파일이 깨졌을 수 있음)")
    return "\n".join(lines).strip()


# ── hwpx ───────────────────────────────────────────────────────────
def _local(tag):
    """'{namespace}p' → 'p'. hwpx는 판마다 이름공간 주소가 달라(2011/paragraph 등) 이름만 본다."""
    return tag.rsplit("}", 1)[-1]


@_guard("hwpx")
def hwpx_text(data):
    """hwpx 파일 바이트(또는 열린 파일) → 글자(hwp_text와 같은 모양). 못 읽으면 ValueError."""
    import xml.etree.ElementTree as ET
    try:
        z = DocumentArchive(_src(data))
    except zipfile.BadZipFile:
        raise ValueError("hwpx 파일이 아님")
    names = z.namelist()
    sections = sorted((n for n in names if re.fullmatch(r"Contents/section\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[0]))
    check_pages(len(sections))
    if not sections:
        raise ValueError("hwpx 본문(Contents/section0.xml)이 없음")
    if "META-INF/manifest.xml" in names and b"encryption" in z.read("META-INF/manifest.xml"):
        raise ValueError("암호가 걸린 hwpx라 읽지 못함. 암호를 풀고 다시 저장해 주세요")
    skip = {"header", "footer", "footNote", "endNote", "hiddenComment"}   # 본문이 아닌 것(hwp의 SKIP_CTRL과 같음)

    def run_text(p):
        # 문단 안 글자(<t>)와 탭·줄바꿈. 표·빼는 컨트롤 안은 들어가지 않는다(표는 따로 행으로)
        out = []

        def go(el):
            for ch in el:
                n = _local(ch.tag)
                if n in skip or n in ("tbl", "p"):   # 표는 따로 행으로, 안에 든 문단(글상자 등)은 walk가 따로 한 줄로
                    continue
                if n == "t":
                    out.append(ch.text or "")
                    for sub in ch:   # <t>글<tab/>글</t> 처럼 안에 낀 제어
                        s = _local(sub.tag)
                        out.append(" " if s in ("tab", "nbSpace", "fwSpace") else "\n" if s == "lineBreak" else "")
                        out.append(sub.tail or "")
                else:
                    go(ch)
        go(p)
        return "".join(out)

    def cell_text(tc):
        texts = []
        for el in tc.iter():
            if _local(el.tag) == "p":
                t = " ".join(run_text(el).split())
                if t:
                    texts.append(t)
        return " ".join(texts)

    lines, total = [], 0

    def walk(el):
        for ch in el:
            n = _local(ch.tag)
            if n in skip:
                continue
            if n == "p":
                t = run_text(ch)
                lines.extend(x.strip() for x in t.split("\n") if x.strip())
                walk(ch)   # 문단 안에 든 표(<run><tbl>)를 찾으러
            elif n == "tbl":
                for tr in (x for x in ch if _local(x.tag) == "tr"):
                    cells = [cell_text(tc) for tc in tr if _local(tc.tag) == "tc"]
                    if any(cells):
                        lines.append(" | ".join(cells))
            else:
                walk(ch)

    for name in sections:
        info = z.getinfo(name)
        total += info.file_size
        if total > MAX_UNPACKED:
            raise ValueError("hwpx 본문이 너무 큼 (풀었을 때 50MB 초과)")
        try:
            root = ET.fromstring(z.read(info))
        except (ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError):
            raise ValueError("hwpx 본문을 읽지 못함 (파일이 깨졌을 수 있음)")
        walk(root)
    return "\n".join(lines).strip()
