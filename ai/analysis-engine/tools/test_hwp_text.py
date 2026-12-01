"""한글(hwp·hwpx) 글자 뽑기 시험 (구현기록 189).

무엇을: analysis.hwp.hwp_text·hwpx_text와 POST /api/extract가 한글 파일 본문을 docx와 같은 모양으로 뽑는지
입력: 이 파일이 직접 만든 작은 hwp(OLE 복합 파일을 손으로 짬)·hwpx(zip) — 가상 RFP 문장·평가항목 표, 실제 자료 없음
판정: 아래 check가 모두 맞으면 통과
  1. hwp: 문단 순서, 탭(인라인 제어 8글자)은 공백, 줄바꿈은 줄바꿈, 확장 제어(표 자리 표시)는 글자에서 빠짐
  2. hwp: 표는 행마다 "칸 | 칸" 한 줄, 칸 안 여러 문단은 공백으로 이어짐, 머리말(daeh)·각주(  nf) 글자는 빠짐
  3. hwp: 압축 본문(FileHeader 속성 0x1)과 비압축 본문이 같은 글, 큰 레코드(크기 0xFFF → 다음 4바이트) 읽음
  4. hwp: 암호(0x2)·배포용(0x4)·OLE 아님·깨진 파일은 ValueError(화면에 그대로 보여도 되는 문장), 압축 폭탄은 한도에서 멈춤
  5. hwpx: 1과 같은 글 + 표 행, 머리말·각주 빠짐, 글상자 안 문단이 두 번 나오지 않음, section10이 section2 뒤
  6. 엔드포인트: .hwp·.hwpx 200 {text, pages: null, chars}, hwpx를 .hwp 이름으로 올려도 200(앞 바이트로 고름),
     깨진 .hwp·배포용 .hwp·.doc는 400
  7. (있으면) HWP_SAMPLES 폴더의 공개 표본: 같은 문서의 hwp·hwpx(noori)가 글자까지 같음 — 저장소 밖이라 없으면 건너뜀
실행: python tools/test_hwp_text.py (엔진 폴더에서)
"""
import io
import os
import struct
import sys
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import hwp as H  # noqa: E402

bad = []


def check(name, got, want):
    if got != want:
        bad.append(name)
        print("틀림:", name, "\n  받음:", repr(got), "\n  기대:", repr(want))


# ── hwp 만들기 ───────────────────────────────────────────────────
def rec(tag, level, body):
    size = len(body)
    if size >= 0xFFF:
        return struct.pack("<I", tag | (level << 10) | (0xFFF << 20)) + struct.pack("<I", size) + body
    return struct.pack("<I", tag | (level << 10) | (size << 20)) + body


def text(s):
    """글자 → PARA_TEXT 내용. '\t'은 인라인 제어 탭(8글자), '§'는 확장 제어(표 자리, 8글자)로 바꿔 넣는다."""
    out = b""
    for ch in s:
        if ch == "\t":
            out += struct.pack("<H", 9) + b"\0" * 12 + struct.pack("<H", 9)
        elif ch == "§":
            out += struct.pack("<H", 11) + b" lbt" + b"\0" * 8 + struct.pack("<H", 11)
        else:
            out += ch.encode("utf-16-le")
    return out + struct.pack("<H", 13)


def para(level, s):
    return rec(H.TAG_PARA_HEADER, level, b"\0" * 22) + rec(H.TAG_PARA_TEXT, level + 1, text(s))


def cell(level, row, col, *paras):
    body = struct.pack("<HHI", len(paras), 0, 0) + struct.pack("<HHHH", col, row, 1, 1) + b"\0" * 20
    return rec(H.TAG_LIST_HEADER, level, body) + b"".join(para(level, p) for p in paras)


LONG = "가" * 2100   # 4200바이트 → 크기 0xFFF 넘는 레코드
SECTION = b"".join([
    para(0, "제안요청서\t본문"),
    para(0, "사업명: 가상 한빛시 민원 상담 시스템\n사업 기간 6개월"),
    para(0, "머리말 앞§") + rec(H.TAG_CTRL_HEADER, 1, b"daeh" + b"\0" * 8) + cell(2, 0, 0, "머리말 글은 빠져야 함"),
    para(0, "평가 항목§") + rec(H.TAG_CTRL_HEADER, 1, b" lbt" + b"\0" * 40) + rec(0x10 + 61, 2, b"\0" * 20)
    + cell(2, 0, 0, "항목") + cell(2, 0, 1, "배점")
    + cell(2, 1, 0, "기술 방안") + cell(2, 1, 1, "30", "(정량)"),
    para(0, "각주 앞§") + rec(H.TAG_CTRL_HEADER, 1, b"  nf" + b"\0" * 8) + cell(2, 0, 0, "각주 글은 빠져야 함"),
    para(0, LONG),
    para(0, "끝 문단"),
])
WANT = "\n".join(["제안요청서 본문", "사업명: 가상 한빛시 민원 상담 시스템", "사업 기간 6개월", "머리말 앞",
                  "평가 항목", "항목 | 배점", "기술 방안 | 30 (정량)", "각주 앞", LONG, "끝 문단"])


def cfb(streams):
    """작은 OLE 복합 파일(CFB v3)을 만든다: {"FileHeader": b, ("BodyText","Section0"): b}. 스트림은 4096바이트 넘게 채워
    작은 스트림 표(mini stream) 없이 보통 섹터에만 둔다(olefile이 읽는 최소 모양)."""
    SS, END, FREE, FATSECT, NOS = 512, 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD, 0xFFFFFFFF
    datas, fat, nxt = [], [FATSECT, END], 2   # 0: FAT, 1: 디렉터리
    starts = []
    for _, b in streams:
        b = b + b"\0" * (max(4096, -(-len(b) // SS) * SS) - len(b))
        n = len(b) // SS
        starts.append(nxt)
        fat += [nxt + i + 1 for i in range(n - 1)] + [END]
        nxt += n
        datas.append(b)
    assert len(fat) <= SS // 4
    fat += [FREE] * (SS // 4 - len(fat))

    def entry(name, typ, left=NOS, right=NOS, child=NOS, start=END, size=0):
        nm = name.encode("utf-16-le") + b"\0\0"
        return (nm + b"\0" * (64 - len(nm)) + struct.pack("<HBB", len(nm), typ, 1) + struct.pack("<III", left, right, child)
                + b"\0" * 16 + b"\0" * 4 + b"\0" * 16 + struct.pack("<IQ", start, size))
    # 크기도 채운 길이로 — 4096 미만이면 olefile이 작은 스트림 표에서 찾는다(채운 0은 hwp에서 크기 0 레코드라 무해)
    dirs = (entry("Root Entry", 5, child=1) + entry("FileHeader", 2, right=2, start=starts[0], size=len(datas[0]))
            + entry("BodyText", 1, child=3) + entry("Section0", 2, start=starts[1], size=len(datas[1])))
    head = (bytes.fromhex("D0CF11E0A1B11AE1") + b"\0" * 16 + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
            + struct.pack("<IIIIIIIII", 0, 1, 1, 0, 4096, END, 0, END, 0) + struct.pack("<I", 0) + struct.pack("<I", FREE) * 108)
    return head + struct.pack(f"<{SS // 4}I", *fat) + dirs + b"".join(datas)


def make_hwp(section=SECTION, flags=0x1):
    fh = b"HWP Document File".ljust(32, b"\0") + struct.pack("<II", 0x05000300, flags) + b"\0" * 216
    body = section
    if flags & 0x1:
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        body = c.compress(section) + c.flush()
    return cfb([("FileHeader", fh), (("BodyText", "Section0"), body)])


# 1~3 hwp
check("hwp 압축 본문", H.hwp_text(make_hwp()), WANT)
check("hwp 비압축 본문", H.hwp_text(make_hwp(flags=0)), WANT)
for flags, word in [(0x3, "암호"), (0x5, "배포용")]:
    try:
        H.hwp_text(make_hwp(flags=flags))
        bad.append(f"{word} 문서가 읽힘")
    except ValueError as e:
        check(f"{word} 문서 → ValueError 문장", word in str(e), True)
for name, data in [("OLE 아님", b"HWP Document File" + b"\0" * 300), ("빈 파일", b""),
                   ("잘린 hwp", make_hwp()[:1500]), ("본문 깨짐", make_hwp()[:-3000] + b"\x07" * 3000)]:
    try:
        H.hwp_text(data)
        if name != "본문 깨짐":   # 뒤쪽만 깨지면 앞 글이 읽힐 수 있음 — 예외만 아니면 됨
            bad.append(f"{name}가 읽힘")
    except ValueError:
        pass
    except Exception as e:  # ValueError 아닌 예외는 500이 됨
        bad.append(f"{name}: {type(e).__name__}")
# 압축 폭탄: 한도를 넘기 전에 멈추는지(한도를 잠시 줄여서)
old = H.MAX_UNPACKED
H.MAX_UNPACKED = 10_000
try:
    H.hwp_text(make_hwp(section=SECTION * 10))
    bad.append("압축 폭탄이 한도를 넘어 풀림")
except ValueError as e:
    check("압축 폭탄 → 50MB 문장", "너무 큼" in str(e), True)
H.MAX_UNPACKED = old

# ── 5 hwpx ───────────────────────────────────────────────────────
NS = ('xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"')


def hp(*runs):
    return "<hp:p>" + "".join(f"<hp:run>{r}</hp:run>" for r in runs) + "</hp:p>"


def tc(*ps):
    return "<hp:tc><hp:subList>" + "".join(hp(f"<hp:t>{p}</hp:t>") for p in ps) + "</hp:subList></hp:tc>"


SEC0 = "".join([
    hp("<hp:t>제안요청서<hp:tab/>본문</hp:t>"),
    hp("<hp:t>사업명: 가상 한빛시 민원 상담 시스템<hp:lineBreak/>사업 기간 6개월</hp:t>"),
    hp("<hp:t>머리말 앞</hp:t>", "<hp:ctrl><hp:header><hp:subList>" + hp("<hp:t>머리말 글은 빠져야 함</hp:t>") + "</hp:subList></hp:header></hp:ctrl>"),
    hp("<hp:t>평가 항목</hp:t>", "<hp:tbl><hp:tr>" + tc("항목") + tc("배점") + "</hp:tr><hp:tr>" + tc("기술 방안") + tc("30", "(정량)") + "</hp:tr></hp:tbl>"),
    hp("<hp:t>각주 앞</hp:t>", "<hp:ctrl><hp:footNote><hp:subList>" + hp("<hp:t>각주 글은 빠져야 함</hp:t>") + "</hp:subList></hp:footNote></hp:ctrl>"),
    hp("<hp:t>R&amp;D 글상자 앞</hp:t>", "<hp:rect><hp:drawText><hp:subList>" + hp("<hp:t>글상자 글</hp:t>") + "</hp:subList></hp:drawText></hp:rect>"),
])


def make_hwpx(sections, manifest=""):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/hwp+zip")
        z.writestr("META-INF/manifest.xml", manifest or "<manifest/>")
        for n, body in sections.items():
            z.writestr(f"Contents/section{n}.xml", f'<?xml version="1.0"?><hs:sec {NS}>{body}</hs:sec>')
    return buf.getvalue()


WANT_X = "\n".join(["제안요청서 본문", "사업명: 가상 한빛시 민원 상담 시스템", "사업 기간 6개월", "머리말 앞",
                    "평가 항목", "항목 | 배점", "기술 방안 | 30 (정량)", "각주 앞", "R&D 글상자 앞", "글상자 글"])
check("hwpx 본문", H.hwpx_text(make_hwpx({0: SEC0})), WANT_X)
check("hwpx 구역 순서(section10은 section2 뒤)",
      H.hwpx_text(make_hwpx({10: hp("<hp:t>셋째</hp:t>"), 2: hp("<hp:t>둘째</hp:t>"), 0: hp("<hp:t>첫째</hp:t>")})), "첫째\n둘째\n셋째")
for name, data in [("암호 hwpx", make_hwpx({0: SEC0}, manifest="<manifest><encryption-data/></manifest>")),
                   ("zip 아님", b"not a zip"), ("본문 없음", make_hwpx({})),
                   ("XML 깨짐", make_hwpx({0: "<hp:p>"})), ("잘린 hwpx", make_hwpx({0: SEC0})[:200])]:
    try:
        H.hwpx_text(data)
        bad.append(f"{name}가 읽힘")
    except ValueError:
        pass
    except Exception as e:
        bad.append(f"{name}: {type(e).__name__}")

# ── 6 엔드포인트 ─────────────────────────────────────────────────
from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402
c = TestClient(server.app)


def post(name, data):
    return c.post("/api/extract", files={"file": (name, data, "application/octet-stream")})


for name, data, want in [("rfp.hwp", make_hwp(), WANT), ("rfp.hwpx", make_hwpx({0: SEC0}), WANT_X),
                         ("hwpx를_hwp로.hwp", make_hwpx({0: SEC0}), WANT_X)]:
    r = post(name, data)
    check(f"{name} 200", r.status_code, 200)
    if r.status_code == 200:
        j = r.json()
        check(f"{name} 글", (j["text"], j["pages"], j["chars"]), (want, None, len(want)))
for name, data in [("깨진.hwp", b"HWP Document File"), ("배포용.hwp", make_hwp(flags=0x5)), ("예전.doc", b"\xd0\xcf\x11\xe0"),
                   ("빈.hwpx", make_hwpx({0: hp("<hp:t>짧음</hp:t>")}))]:
    r = post(name, data)
    check(f"{name} 400", r.status_code, 400)

# ── 7 공개 표본(있으면) ──────────────────────────────────────────
samples = Path(os.environ.get("HWP_SAMPLES", "/nonexistent"))
if (samples / "noori.hwp").exists() and (samples / "noori.hwpx").exists():
    a = H.hwp_text((samples / "noori.hwp").read_bytes())
    b = H.hwpx_text((samples / "noori.hwpx").read_bytes())
    check("표본 noori: hwp와 hwpx 글이 같음", a, b)
    check("표본 noori: 표 행", "이륙 중량 | 200 톤 | 52.1 톤" in a, True)
else:
    print("공개 표본 없음(HWP_SAMPLES) — 7번 건너뜀")

print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
