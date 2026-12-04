"""스크립트 한 장 AI로 고치기(POST /api/projects/{pid}/script/rewrite, analysis/script_rewrite.py) 시험 — 12/2 인서 요청.

무엇
  ① 근거 글: 이 장의 슬라이드 글·제목·메시지·RFP 조각이 들어가고, 다른 장 슬라이드 글·다른 장 스크립트는 안 들어가는지
  ② mode마다 고치는 방법 글이 바뀌는지, 빈 글 REWRITE는 "(비어 있음)"으로 보내는지
  ③ 숫자: 근거에 없는 숫자를 쓰면 한 번 다시 고치고(주의 글에 그 숫자), 다시 고쳐서 없어지면 [], 남으면 unverified_numbers
     한글 숫자·단위(370통 ≠ 370명)·쉼표 숫자·장 번호 (#266 리뷰) / [동작]·끊어 읽기 표시 빠짐 → missing_marks /
     더 짧게가 85%보다 길면 한 번 더 → shortened_ratio / 시드 없음 / mode별 출력 몫
  ④ 모델 답의 머리말("고친 글:")·감싼 따옴표를 떼는지, 빈 답은 한 번 다시, 두 번 다 비면 503
  ⑤ 엔드포인트: mode·slide_no·text 잘못 400, 빈 글은 REWRITE만, 없는 발표 건 404, 깨진 발표 건 503, LLM 실패 503,
     입력 한도 413, 엔진 토큰(서버 토큰 없음 403·요청 토큰 없음 401, LLM 0번), 발표 건 파일을 바꾸지 않음
방법: 실제 LLM 없이 — llm.call_llm을 정해진 답을 돌려주는 대역으로 바꾼다
실행: .venv/bin/python tools/test_script_rewrite.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402
from analysis import llm, script_rewrite as SR  # noqa: E402

c = TestClient(server.app)
fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


PROJECT = {
    "id": "abcd1234", "title": "한빛시 민원 AI",
    "slides_text": "[슬라이드 1]\n표지 한빛시\n[슬라이드 3]\n상담 370통 감소 목표\n[슬라이드 4]\n예산 120억",
    "slide_titles": ["표지", "목차", "기대 효과", "사업비"],
    "script_text": "[슬라이드 3]\n하루 상담이 크게 줄어듭니다.\n\n[슬라이드 4]\n사업비는 120억입니다.",
    "messages": [{"id": "M1", "text": "정답률 90% 못 미치면 확대 안 함"}],
    "rfp_text": "제안사는 상담 감소 목표를 제시하여야 한다.\n보안 인증 ISMS-P를 갖추어야 한다.",
    "proposal_text": "",
}

calls = []


def fake(answers):
    """차례로 답을 돌려주는 대역 LLM. 받은 (system, user)를 calls에 쌓는다."""
    it = iter(answers)

    def f(system, user, schema, **k):
        calls.append((system, user))
        return next(it)
    return f


# ① ② 근거 글·고치는 방법
calls.clear()
llm.call_llm = fake([{"text": "상담 370통 감소."}])
out = SR.rewrite(PROJECT, 3, "하루 상담이 크게 줄어듭니다.", "SHORTER")
user = calls[0][1]
check("고친 글", out["text"], "상담 370통 감소.")
check("더 짧게: 줄어든 비율", out["shortened_ratio"], round(len("상담 370통 감소.") / len("하루 상담이 크게 줄어듭니다."), 2))
check("이 장 슬라이드 글(370 근거)이라 숫자 문제 없음", out["unverified_numbers"], [])
check("다시 고치지 않음", (out["retried"], len(calls)), (False, 1))
for want in ("[이 장의 슬라이드 글]\n제목: 기대 효과\n상담 370통 감소 목표", "정답률 90% 못 미치면 확대 안 함",
             "RFP: 제안사는 상담 감소 목표를 제시하여야 한다.", SR.MODES["SHORTER"], "[지금 글]\n하루 상담이 크게 줄어듭니다."):
    check(f"입력에 '{want[:20]}…'", want in user, True)
n = len("하루 상담이 크게 줄어듭니다.")
check("더 짧게: 목표 글자 수를 알려 줌", f"지금 글은 {n}자이니 {round(n * SR.SHORTER_RATIO)}자 안팎" in user, True)
check("다른 장 슬라이드 글(예산 120억)은 안 넣음", "예산 120억" in user, False)
check("다른 장 스크립트는 안 넣음", "사업비는 120억입니다" in user, False)

calls.clear()
llm.call_llm = fake([{"text": "기대 효과를 말씀드리겠습니다."}])
SR.rewrite(PROJECT, 3, "", "REWRITE")
check("빈 글 REWRITE → (비어 있음)", "[지금 글]\n(비어 있음)" in calls[0][1], True)
check("REWRITE 방법 글", SR.MODES["REWRITE"] in calls[0][1], True)

# ③ 숫자: 지어낸 숫자 → 한 번 다시
calls.clear()
llm.call_llm = fake([{"text": "하루 상담이 500통 줄어듭니다."}, {"text": "하루 상담이 370통 줄어듭니다."}])
out = SR.rewrite(PROJECT, 3, "하루 상담이 크게 줄어듭니다.", "REWRITE")
check("지어낸 숫자 → 다시 고침", (out["retried"], len(calls)), (True, 2))
check("다시 고칠 때 주의 글에 그 숫자", "근거 글에 없는 숫자(500통)" in calls[1][1], True)
check("다시 고친 글엔 문제 없음", (out["text"], out["unverified_numbers"]), ("하루 상담이 370통 줄어듭니다.", []))

calls.clear()
llm.call_llm = fake([{"text": "500통, 30% 줄어듭니다."}, {"text": "500통 줄어듭니다."}])
out = SR.rewrite(PROJECT, 3, "하루 상담이 크게 줄어듭니다.", "REWRITE")
check("다시 고쳐도 남으면 unverified_numbers", out["unverified_numbers"], ["500통"])
check("세 번은 안 부름", len(calls), 2)
check("지금 글의 숫자는 근거", SR._bad_numbers("2단계 3개", "2단계로 3개를"), [])
check("REWRITE는 shortened_ratio null", out["shortened_ratio"], None)

# ③-2 숫자 읽기 (#266 은주 1·승민 3)
check("한글 숫자도 봄(삼백 통 ↔ 370통)", SR._bad_numbers("하루 삼백 통이 줄어요", "하루 370통 감소"), ["삼백 통"])
check("한글 숫자가 근거와 같으면 통과", SR._bad_numbers("하루 삼백칠십 통이 줄어요", "하루 370통 감소"), [])
check("퍼센트·달 한글", SR._bad_numbers("구십 퍼센트, 여섯 달", "정답률 90%로 6개월 운영"), [])
check("단위가 다르면 다른 숫자(370명 ↔ 370통)", SR._bad_numbers("370명이 줄어요", "하루 370통 감소"), ["370명"])
check("쉼표 숫자(1,200억 ↔ 1200억)", SR._bad_numbers("사업비 1,200억 원", "사업비는 1200억"), [])
check("쉼표 숫자 단위 없이", SR._bad_numbers("1,200 건의 요청", "1200 요청"), [])
check("근거 120억 원 ↔ 고친 글 120억 통과(#266 승민 재리뷰)", SR._bad_numbers("사업비는 120억입니다", "사업비 120억 원"), [])
check("근거 10억 원 ↔ 고친 글 10억 통과", SR._bad_numbers("10억 들어요", "총 10억 원"), [])
check("그래도 370명 ↔ 370통은 걸림", SR._bad_numbers("370명이 줄어요", "하루 370통 감소"), ["370명"])
check("단위 없는 500 ↔ 370통은 걸림", SR._bad_numbers("500 줄어요", "하루 370통 감소"), ["500"])
check("장 번호는 근거", SR._bad_numbers("3장에서는 이렇게 말합니다", "글", slide_no=3), [])
check("다른 장 번호는 걸림", SR._bad_numbers("5장에서는", "글", slide_no=3), ["5"])

# ③-3 표시 (#266 은주 2)
OLD = "이렇게 AI가 맡으면 / 하루 상담이 줄어듭니다. // [손바닥 펼침] 저녁에도 안내합니다. 24/7 운영"
check("표시가 다 있으면 []", SR._missing_marks("AI가 맡으면 / 상담이 줄어요. // [손바닥 펼침] 저녁에도 안내해요. 24/7", OLD, "TONE"), [])
check("동작·끊어 읽기 빠짐", SR._missing_marks("AI가 맡으면 상담이 줄어요. 저녁에도 안내해요.", OLD, "TONE"),
      ["[손바닥 펼침]", "// 1개 중 0개", "/ 1개 중 0개"])
check("24/7의 /는 끊어 읽기로 안 셈", SR._pauses("24/7 운영 / 끝"), {"/": 1, "//": 0})
check("SHORTER는 동작 표시만 봄", SR._missing_marks("[손바닥 펼침] 상담이 줄어요.", OLD, "SHORTER"), [])
calls.clear()
llm.call_llm = fake([{"text": "AI가 맡으면 상담이 줄어요. 저녁에도 안내해요."},
                     {"text": "이렇게 AI가 맡으면 / 상담이 줄어요. // [손바닥 펼침] 저녁에도 안내해요."}])
out = SR.rewrite(PROJECT, 3, OLD, "TONE")
check("표시 빠짐 → 한 번 다시", (out["retried"], len(calls), out["missing_marks"]), (True, 2, []))
check("다시 고칠 때 주의 글에 빠진 표시", "[손바닥 펼침]" in calls[1][1].split("[주의]")[1], True)
calls.clear()
llm.call_llm = fake([{"text": "상담이 줄어요."}, {"text": "상담이 줄어요."}])
out = SR.rewrite(PROJECT, 3, OLD, "TONE")
check("다시 고쳐도 빠지면 missing_marks", out["missing_marks"], ["[손바닥 펼침]", "// 1개 중 0개", "/ 1개 중 0개"])

# ③-4 더 짧게가 덜 줄면 한 번 더 (#266 은주 3)
LONG = "하루 상담이 크게 줄어듭니다. 저녁과 주말에도 안내합니다. 대기 시간도 짧아집니다."
calls.clear()
llm.call_llm = fake([{"text": LONG[:-3] + "요."}, {"text": "하루 상담이 줄고 저녁에도 안내합니다."}])
out = SR.rewrite(PROJECT, 3, LONG, "SHORTER")
check("덜 줄면 한 번 다시", (out["retried"], len(calls)), (True, 2))
check("다시 고칠 때 주의 글에 목표 글자 수", f"{round(len(LONG) * SR.SHORTER_RATIO)}자 안팎으로 더 줄여라" in calls[1][1], True)
check("다시 줄인 비율", out["shortened_ratio"], round(len("하루 상담이 줄고 저녁에도 안내합니다.") / len(LONG), 2))

# ③-5 시드 없음·mode별 출력 몫 (#266 승민 1·2)
seeds = []
llm.call_llm = lambda system, user, schema, **k: seeds.append(k.get("seed")) or {"text": "상담이 줄어요."}
SR.rewrite(PROJECT, 3, "상담이 줄어요.", "TONE")
check("시드를 넘기지 않음", seeds, [None])
check("출력 몫: SHORTER < TONE < REWRITE", SR.out_tokens_for("가" * 3000, "SHORTER") < SR.out_tokens_for("가" * 3000, "TONE")
      < SR.out_tokens_for("가" * 3000, "REWRITE"), True)
check("출력 몫 최소", SR.out_tokens_for("", "SHORTER"), SR.MIN_OUT)

# ④ 답 다듬기
check("머리말 뗌", SR._clean({"text": "고친 글: 안녕하십니까."}), "안녕하십니까.")
check("감싼 따옴표 뗌", SR._clean({"text": "“안녕하십니까.”"}), "안녕하십니까.")
calls.clear()
llm.call_llm = fake([{"text": "  "}, {"text": "상담이 줄어요."}])
out = SR.rewrite(PROJECT, 3, "상담이 줄어듭니다.", "TONE")
check("첫 답이 빈 글이면 한 번 다시(#266 은주 재리뷰)", (out["text"], out["retried"], len(calls)), ("상담이 줄어요.", True, 2))
check("다시 고칠 때 빈 글이었다고 알려 줌", "빈 글을 돌려줬다" in calls[1][1], True)
llm.call_llm = fake([{"text": "  "}, {"text": " "}])
try:
    SR.rewrite(PROJECT, 3, "글", "TONE")
    check("두 번 다 빈 답 → ValueError", False, True)
except ValueError:
    check("두 번 다 빈 답 → ValueError", True, True)

# ⑤ 엔드포인트
orig = server.PROJECTS, getattr(server, "ENGINE_TOKEN", "")
with tempfile.TemporaryDirectory() as d:
    server.PROJECTS = Path(d)
    server.ENGINE_TOKEN = "s3cret"
    H = {"X-Engine-Token": "s3cret"}
    pf = server.PROJECTS / "abcd1234.json"
    pf.write_text(json.dumps(PROJECT, ensure_ascii=False))
    before = pf.read_text()
    url = "/api/projects/abcd1234/script/rewrite"
    ok = {"slide_no": 3, "text": "하루 상담이 크게 줄어듭니다.", "mode": "TONE"}

    llm.call_llm = fake([{"text": "하루 상담이 많이 줄어요."}])
    r = c.post(url, headers=H, json=ok)
    check("200", r.status_code, 200)
    check("응답 칸", sorted(r.json()), ["changed_conditions", "materials_trimmed", "missing_marks", "model", "retried",
                                       "shortened_ratio", "text", "unverified_numbers"])  # changed_conditions: W-E2·C7
    check("발표 건 파일 그대로(저장 안 함)", pf.read_text(), before)

    calls.clear()
    llm.call_llm = fake([])
    for name, body in (("mode 틀림", {**ok, "mode": "FUNNY"}), ("slide_no 0", {**ok, "slide_no": 0}),
                       ("slide_no 글자", {**ok, "slide_no": "3"}), ("slide_no true", {**ok, "slide_no": True}),
                       ("text 숫자", {**ok, "text": 3}), ("text 5001자", {**ok, "text": "가" * 5001}),
                       ("빈 글 SHORTER", {**ok, "text": " ", "mode": "SHORTER"})):
        check(f"{name} 400", c.post(url, headers=H, json=body).status_code, 400)
    check("잘못된 요청은 LLM 0번", len(calls), 0)
    llm.call_llm = fake([{"text": "기대 효과를 말씀드리겠습니다."}])
    check("빈 글 REWRITE 200", c.post(url, headers=H, json={**ok, "text": "", "mode": "REWRITE"}).status_code, 200)
    check("없는 발표 건 404", c.post("/api/projects/ffffffff/script/rewrite", headers=H, json=ok).status_code, 404)
    (server.PROJECTS / "bbbb1234.json").write_text("{깨짐")
    check("깨진 발표 건 503", c.post("/api/projects/bbbb1234/script/rewrite", headers=H, json=ok).status_code, 503)

    def boom(*a, **k):
        raise ConnectionError("LLM 꺼짐")
    llm.call_llm = boom
    check("LLM 실패 503", c.post(url, headers=H, json=ok).status_code, 503)

    def too_long(*a, **k):
        raise llm.InputTooLong("넘침")
    llm.call_llm = too_long
    check("입력 한도 413", c.post(url, headers=H, json=ok).status_code, 413)

    calls.clear()
    llm.call_llm = fake([])
    server.ENGINE_TOKEN = None
    check("서버 토큰 없음 403", c.post(url, headers=H, json=ok).status_code, 403)
    server.ENGINE_TOKEN = "s3cret"
    check("요청 토큰 없음 401", c.post(url, json=ok).status_code, 401)
    check("토큰 막힘은 LLM 0번", len(calls), 0)
server.PROJECTS, server.ENGINE_TOKEN = orig

# ── W-E6 표를 대본 재료로 (작업문서 F8 — 별도 PPTX, 한빛시 실측과 섞지 않음) ──
import tempfile as _tf  # noqa: E402
from zipfile import ZipFile as _Zip  # noqa: E402
from fastapi.testclient import TestClient as _TC  # noqa: E402

_NS = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
       'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"')


def _p(t):
    return f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>"


def _row(*vals):
    return "<a:tr>" + "".join(f"<a:tc><a:txBody>{_p(v)}</a:txBody></a:tc>" for v in vals) + "</a:tr>"


_TABLE = ("<p:graphicFrame><a:graphic><a:graphicData><a:tbl>" + _row("항목", "기준", "미달 시 조치")
          + _row("정답률", "95% 이상", "확대 제외") + _row("응답 시간", "3분 이내", "재측정") + "</a:tbl></a:graphicData></a:graphic></p:graphicFrame>")
orig = (server.PROJECTS, server.ENGINE_TOKEN)
with _tf.TemporaryDirectory() as d:
    server.PROJECTS = Path(d)
    deck = Path(d) / "table.pptx"
    with _Zip(deck, "w") as z:
        z.writestr("ppt/slides/slide1.xml", f"<p:sld {_NS}><p:sp><p:txBody>{_p('시범 운영 기준')}</p:txBody></p:sp>{_TABLE}</p:sld>")
        z.writestr("ppt/slides/slide2.xml", f"<p:sld {_NS}><p:sp><p:txBody>{_p('기대 효과')}</p:txBody></p:sp></p:sld>")
    tc = _TC(server.app)
    pid = tc.post("/api/projects", json={"title": "표 시험"}).json()["id"]
    with deck.open("rb") as f:
        r = tc.post(f"/api/projects/{pid}/slides", files={"file": ("table.pptx", f, "application/vnd.openxmlformats-officedocument.presentationml.presentation")})
    check("W-E6 표 있는 pptx 올림 200", r.status_code, 200)
    pr = server.load_project(pid)
    check("W-E6 slide_tables는 표 있는 장만", sorted(pr.get("slide_tables") or {}), ["1"])
    mat, _ = SR.materials(pr, 1, "", 4000)
    check("W-E6 표 있는 장: 재료에 [이 장의 표]와 머리글·셀 줄", ("[이 장의 표]" in mat, "항목: 정답률 · 기준: 95% 이상 · 미달 시 조치: 확대 제외" in mat),
          (True, True))
    check("W-E6 표 줄은 슬라이드 글에 한 번만(중복 없음)", mat.count("기준: 95% 이상"), 1)
    mat2, _ = SR.materials(pr, 2, "", 4000)
    check("W-E6 표 없는 장: 그대로(표 칸 없음)", ("[이 장의 표]" in mat2, "기대 효과" in mat2), (False, True))
    long_ = dict(pr, slides_text="[슬라이드 1]\n" + "가" * 700 + "\n" + pr["slides_text"].split("\n", 2)[2])
    mat3, _ = SR.materials(long_, 1, "", 4000)
    check("W-E6 본문이 600자를 넘어도 표는 빠지지 않음", "기준: 3분 이내" in mat3, True)
    # #344 지원 님 리뷰: 1200자 경계에서 "95%"·"확대하지 않는다"가 중간에서 잘리면 안 됨 — 줄째 빼고 trimmed
    for cut_at, tail in (("9", "항목: 정답률 · 기준: 95% 이상"), ("확대하", "항목: 정답률 · 미달 시 조치: 확대하지 않는다")):
        end = tail.index(cut_at) + len(cut_at)       # 예전 방식이면 tail의 이 글자까지만 들어감
        need = SR.TABLE_CHARS - 1 - end              # 앞 줄들 길이(줄바꿈 포함) = 1200 − (줄바꿈 1) − end
        filler = ["가" * 99] * (need // 100)
        rest = need - len("\n".join(filler)) - (1 if filler else 0)
        if rest > 0:
            filler.append("다" * rest)
        lines = filler + [tail]
        check(f"리뷰 '{cut_at}' 경계 맞춤(예전 방식이면 '{cut_at}'에서 잘림)", "\n".join(lines)[:SR.TABLE_CHARS].endswith(cut_at), True)
        orig_lines = SR.M.table_lines
        SR.M.table_lines = lambda t, _l=lines: list(_l)
        try:
            mat, trimmed = SR.materials({"slides_text": "[슬라이드 1]\n본문", "slide_tables": {"1": [{}]}}, 1, "", 20000)
        finally:
            SR.M.table_lines = orig_lines
        check(f"리뷰 '{cut_at}': 그 줄은 통째로 빠지고 trimmed", (tail in mat, cut_at in mat.splitlines()[-1], trimmed), (False, False, True))
        check(f"리뷰 '{cut_at}': 틀린 9%가 근거로 통과하지 않음", SR._bad_numbers("정답률은 9%입니다.", mat, 1), ["9%"])
    # 슬라이드 본문: 앞 줄 5×99 + 84자 + 줄바꿈 → 예전 600자 자르기면 마지막 줄이 "정답률 기준은 9"에서 잘림
    long_slide = {"slides_text": "[슬라이드 1]\n" + "\n".join(["가" * 99] * 5) + "\n" + "나" * 84 + "\n정답률 기준은 95% 이상입니다"}
    mat, trimmed = SR.materials(long_slide, 1, "", 20000)
    check("리뷰 슬라이드 본문 600자도 줄 단위·trimmed", ("정답률 기준은 9" in mat, trimmed), (False, True))
    tc.put(f"/api/projects/{pid}", json={"slides_text": "[슬라이드 1]\n직접 고친 글"})
    check("W-E6 발표 자료 글을 직접 바꾸면 slide_tables 지움", "slide_tables" in server.load_project(pid), False)
server.PROJECTS, server.ENGINE_TOKEN = orig

# ⑥ 머리 줄(12/4 인서 님): 장 첫 줄의 "PDF 1쪽 · 제안 소개"는 장 제목 — 모델에 보내지 않고 고친 글 앞에 다시 붙임
HEADED = "PDF 1쪽 · 제안 소개\n\n안녕하세요. 워런 스트리트 40-50번지 개발 제안을 소개하겠습니다."
check("머리 줄 떼기", SR.split_heading(HEADED),
      ("PDF 1쪽 · 제안 소개\n\n", "안녕하세요. 워런 스트리트 40-50번지 개발 제안을 소개하겠습니다."))
check("내보내기 모양 [1장 · 제목]도 머리 줄", SR.split_heading("[1장 · 회사 소개]\n본문입니다.")[0], "[1장 · 회사 소개]\n")
check("동작 표시만 있는 첫 줄은 대사", SR.split_heading("[손바닥 펼침]\n본문입니다.")[0], "")
check("문장으로 끝나는 첫 줄은 대사", SR.split_heading("안녕하세요\n둘째 줄")[0], "")
check("머리 줄뿐이면 떼지 않음", SR.split_heading("PDF 1쪽 · 제안 소개"), ("", "PDF 1쪽 · 제안 소개"))
for mode in ("REWRITE", "SHORTER", "TONE"):
    calls.clear()
    llm.call_llm = fake([{"text": "안녕하세요. 워런 스트리트 개발 제안을 소개합니다."}])
    out = SR.rewrite(PROJECT, 1, HEADED, mode)
    check(f"⑥ {mode}: 머리 줄이 빠진 답도 뜻 바뀜 아님 · 다시 묻지 않음",
          (out["changed_conditions"], out["retried"], len(calls)), ([], False, 1))
    check(f"⑥ {mode}: 돌려주는 글 앞에 머리 줄을 그대로", out["text"].startswith("PDF 1쪽 · 제안 소개\n\n안녕하세요."), True)
    check(f"⑥ {mode}: 모델에는 머리 줄을 보내지 않음", "PDF 1쪽" in calls[0][1].split("[지금 글]")[1].split("\n\n[")[0], False)
# 다시 고치게 하는 안내문이 "실적으로 바꾸지 말고"로 읽히는지 (전에는 "기준·목표·예상은 실적으로,"에서 끊겨 바꾸라는 뜻으로 읽힘)
calls.clear()
llm.call_llm = fake([{"text": "정답률 95%를 달성했습니다."}, {"text": "정답률 기준은 95% 이상입니다."}])
SR.rewrite(PROJECT, 1, "정답률 기준은 95% 이상입니다.", "TONE")
check("⑥ 다시 고칠 때 '실적으로 바꾸지 말고'", "실적으로 바꾸지 말고" in calls[1][1], True)

print("실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
