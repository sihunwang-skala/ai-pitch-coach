"""음성 + 모션 + 전사문을 같은 시간축으로 합쳐 리포트 하나를 만든다.

v0.5에서 더한 것 (docs/검토_1104_반영사항.md)
- 발표 건(project): 꼭 전달할 메시지, 제한 시간, RFP·제안서, 공식 용어, 평가위원 구성을 리허설에 함께 넘긴다
- 메시지 전달 확인(N2, M1), 다시 하기 구간(M5), 시간·슬라이드(E3, E5), 숫자·용어 점검(N4, E4),
  지난 회차 전문가 의견 반영(R1), 다음 리허설 목표(E2), 질문 재료 바꾸기(M2)

v0.5 이후 (11/6, 결정기록 13·구현기록 31~33)
- 입력 = 발표 영상 + 발표 자료 + 발표 스크립트. 리허설에 대본이 없으면 발표 건 스크립트를 쓴다
- 업로드 영상은 슬라이드 넘긴 시각이 없어서 스크립트로 슬라이드 시작·말하지 않은 슬라이드를 추정한다
- 숫자 대조의 "우리 문서" = 제안서, 없으면 발표 자료 + 스크립트
- reuse_words: 전사를 다시 하지 않고 발표 건만 바꿔 재채점 (tools/reanalyze_project.py)

전체 순서 (인계 문서 2절의 ⓪~⑩): ⓪ 발표 건 준비(server·messages.py) → ①② 영상 감지·올리기(브라우저)
→ 여기 analyze(): ③ 받아 적기 → ④ 말 지표 → ⑤ 몸 지표 → ⑥ 스크립트·슬라이드·숫자 → ⑦ AI 판정
→ ⑧ 점수·구간 지적 → ⑨ AI 코칭 → ⑩ 리포트·다음 목표

사용(예시 데이터): .venv/bin/python -m analysis.pipeline samples/sample_first "회의록 자동화 제안"
"""
import copy
import json
import subprocess
import sys
import time
from pathlib import Path

from . import audio as A
from . import clock, timeline as timeline_schema
from .timeline import valid_frames as valid_frames  # offline callers imported this from pipeline
from . import crosscheck, goals, habits, impressions, llm, motion, pause_context, qa, restarts, rules, scoring
from . import qa_materials as QM
from . import coverage, registry, strategy  # 배점 커버리지·4축 레지스트리 (구현기록 139)
from . import script as S
from . import messages as deck_messages
from . import slide_check, slide_video, stt_double_check
from . import pretalk  # 발표 시작 전 점검 대화 빼기·총점 보류 (구현기록 204)

ROOT = Path(__file__).resolve().parent.parent
RUBRIC_PATH = ROOT / "rubric.json"


# report.json 모양(칸 구성)의 버전. 칸을 더하거나 바꿀 때마다 올리고 팀에 알린다 (rubric_version은 기준표 버전이라 다름)
# rubric_version은 기준값이 그대로여도 점수 계산 코드가 바뀌면 올린다 — 팀은 같은 rubric_version끼리만 비교한다 (0.6, 결정기록 21 / 0.7 고개 숙임, 구현기록 63)
# 1.0 (2026-11-08): findings에 code·value·baseline·slide·tip, 맨 위에 schemaVersion·status·error·attemptId
SCHEMA_VERSION = "1.9"  # 1.1: findings[].events(정확한 시각) 추가 (구현기록 46) / 1.2: habits(말버릇)·impressions(청중 인상) 추가, 둘 다 점수에 안 씀 (구현기록 74·78)
# 1.3 (11/19): total_items(총점에 들어간 항목) 추가, items.{id}.focus는 항목 점수가 없거나 만점이면 null (구현기록 86)
# 1.4 (11/27): total_100(총점을 100점으로, (총점−1)÷4×100)·total_basis({used, of} 몇 개 항목으로 낸 총점)·items.{id}.score_100 추가. 다른 칸 그대로 (구현기록 100)

# 1.5: slides[]에 영상 감지 출처와 장별 발화량·시간·속도 추가
# 1.6: 영상 구간별 slide_id와 재방문을 묶은 slide_totals 추가
# 1.7: 숫자·용어 판정 상태 추가(구현기록 130·131). crosscheck.mismatches[]에 status·base_kind·checks·prob,
#      kind에 새 값 3개("확인해 보세요"·"고쳐 말함 — 확인해 보세요"·"판정 불가 — 사람 확인"), terms.terms[]·variants[]에 status(·prob).
#      지운 칸·이름 바뀐 칸 없음. 백엔드는 kind를 글자 그대로 넘기고 schemaVersion은 "1."로 시작만 보며, 프론트 kind 타입은 string이라
#      새 값도 그대로 보인다(빨강은 '틀림'만). 새 값에 맞춘 화면 문구·enum은 프론트 몫
# 1.8: 칸만 추가, 지운·바꾼 칸 없음, 모두 점수 밖(total·items 그대로)
#      coverage(배점표·요구사항 추적 표·배점 가중 커버리지·알림·요건 경계·산술, 구현기록 132~139) · registry(4축 사실·메시지 근거 상태) ·
#      rule_checks(규정 점검 RC1~RC6, 140·141) · qa_materials[]·qa_materials_info·qa_cards·evaluator_view·backup_slides(질문 재료, 142~146) ·
#      message_quality(메시지 품질 경고, 156) · messages.checks[].level·missing_numbers·partial(부분 전달, 157).
#      발표 건(project)이 없으면 coverage·registry·rule_checks·message_quality는 null
#      findings[]·findings_raw[].quote(그 구간에 말하던 문장, 못 찾으면 null — 질의응답 질문 재료, 12/3 #300)

def load_rubric():
    """기준표(rubric.json)를 읽는다. 지표별 만점 기준·비중·구간 지적 규칙이 들어 있다."""
    return json.loads(RUBRIC_PATH.read_text())


def face_summary(frames):
    """얼굴 계수 6개의 평균. 얼굴이 안 보인 프레임은 0이 아니라 빈 값으로 뺀다 (Cue와 같은 방식).

    입력: frames 감지 프레임 (face = 얼굴이 보였나, fc = 얼굴 계수 {이름: 값})
    출력: {"observed_ratio": 얼굴이 보인 프레임 비율, "mean": {계수: 평균}} — 얼굴이 한 번도 안 보이면 None
    """
    fc = [f["fc"] for f in frames if f.get("face") and f.get("fc")]
    if not fc:
        return None
    values = {}
    for frame in fc:
        for name, value in frame.items():
            values.setdefault(name, []).append(value)
    return {"observed_ratio": round(sum(bool(f.get("face")) for f in frames) / len(frames), 2),
            "mean": {name: round(sum(samples) / len(samples), 3) for name, samples in values.items()}}


def project_messages(project):
    """발표 건의 꼭 전달할 메시지 중 글이 비어 있지 않은 것만 돌려준다. 발표 건이 없으면 []."""
    return [m for m in (project or {}).get("messages", []) if m.get("text", "").strip()]


def rubric_for(context, project):
    """상황 체크를 더하고, 꼭 전달할 메시지가 있으면 S1(LLM이 핵심을 짐작)을 뺀다 (검토 M1).

    입력: context 발표자가 고른 상황(결정 요청·사과 등), project 발표 건
    출력: 이번 리허설에 쓸 기준표(원본 rubric.json은 바꾸지 않고 복사본을 고침)
    근거: S1은 LLM이 "핵심이 뭔지" 짐작하는 체크라 흔들렸다. 메시지가 정해져 있으면 짐작할 필요가 없다 (결정기록 8)
    """
    rubric = scoring.apply_context(load_rubric(), context)
    if project_messages(project) and "structure" in rubric["items"]:
        rubric = copy.deepcopy(rubric)
        st = rubric["items"]["structure"]
        st["checks"] = [c for c in st["checks"] if c["id"] != "S1"]
        st["note_messages"] = "꼭 전달할 메시지가 있어 S1(핵심 메시지를 말로 밝힘)은 메시지별 전달 확인으로 대신함"
    return rubric


def with_project_script(timeline, project):
    """대본이 비어 있으면 발표 건의 스크립트를 쓴다 (결정기록 13). analyze·rescore가 같은 규칙을 쓰게 함수로 (구현기록 218)."""
    if not (timeline.get("script") or "").strip() and (project or {}).get("script_text"):
        return {**timeline, "script": project["script_text"]}
    return timeline


def score_version(rubric, live=False, exclude_restarts=False):
    """점수를 나란히 둘 수 있는 조건을 담은 버전 문자 (기준표 1.1, 구현기록 216).

    왜: 백엔드는 rubric_version이 같은 회차끼리만 점수를 잇는다(ReportAssembler.scoreHistory·PreviousAttemptFinder).
        그런데 같은 기준표 안에서도 ① 꼭 전달할 메시지를 넣으면 구성 체크가 바뀌고(S1 → 메시지 전달 비율)
        ② 상황(결정 요청·사과)을 고르면 지표 비중·기준이 바뀌고 ③ 실시간 녹화는 15~30초 조각으로 받아 적어 업로드와 조건이 다르다.
        이런 회차가 같은 "1.0"으로 나와 3·4회차 구성 점수가 30점 뛰는 일이 생겼다(12/3 승민 님 질문, 진행기록).
    방법: 기준표 버전 뒤에 상황 → msg → live → exclude-restarts 순서로 조건을 붙인다.
    """
    tags = list(rubric.get("applied_context") or [])
    if (rubric.get("items", {}).get("structure") or {}).get("note_messages"):
        tags.append("msg")
    if live:
        tags.append("live")
    if exclude_restarts:
        tags.append("exclude-restarts")
    return "+".join([str(rubric["version"])] + tags)


def score_conditions(rubric, live=False, exclude_restarts=False):
    """score_version을 칸으로 나눈 것 — 화면이 "왜 비교가 안 되는지"를 말할 때 쓴다 (구현기록 216)."""
    return {"rubric": str(rubric["version"]), "context": list(rubric.get("applied_context") or []),
            "messages": bool((rubric.get("items", {}).get("structure") or {}).get("note_messages")), "live": bool(live),
            "exclude_restarts": bool(exclude_restarts)}


def time_info(project, duration, messages):
    """제한 시간 대비 얼마나 썼는지 계산한다.

    입력: project 발표 건(time_limit_min 분), duration 발표 길이(초), messages 메시지 판정 결과
    출력: {"limit_sec", "used_ratio": 쓴 비율, "over_sec": 넘긴 초, "left_sec": 남긴 초,
          "messages_at": [{id, t}] 전달한 메시지를 몇 초에 말했나(시간 막대에 표시)}. 제한 시간이 없으면 None
    """
    limit = (project or {}).get("time_limit_min")
    if not limit:
        return None
    limit_sec = float(limit) * 60
    at = [{"id": c["id"], "t": c["t"]} for c in (messages or {}).get("checks", []) if c["pass"] and c["t"] is not None]
    return {"limit_sec": limit_sec, "used_ratio": round(duration / limit_sec, 2),
            "over_sec": round(max(0.0, duration - limit_sec), 1), "left_sec": round(max(0.0, limit_sec - duration), 1),
            "messages_at": at}


# [설계값] 대본 추정(그 장의 첫 대사 시각)이 영상 전환보다 이만큼 이르게 잡혀도 그 구간의 장으로 본다
SCRIPT_PAGE_SLACK = 1.0


def pick_slide_marks(timeline, video_marks, estimated):
    """영상에서 찾은 장 표시(slide_video)를 쓸지 정하고, 쪽을 못 알아본 구간은 대본 추정 장 번호로 채운다.

    왜: 리포트 장별 막대 숫자는 발표 PPT 장 번호여야 하는데, 영상 장 찾기 결과가 대본 추정을 늘 덮어써서 PPT 화면이 안 찍힌
        영상은 "?" 한 칸, 쪽을 못 알아본 구간은 "?"로 나왔다 (12/3 인서)
    입력: timeline (분석 요청), video_marks (slide_video.detect 결과, source="video"), estimated (script.slide_marks: [{"n","t"}] 또는 None)
    출력: (slide_info에 넘길 timeline, 경고 문장 또는 None). video_marks는 고치지 않고 복사본을 고친다
      ① 표시가 없으면 timeline 그대로
      ② 표시가 0초 하나뿐이고 쪽도 못 알아봤고 실측 끝(end)도 없으면(PPT가 안 찍힌 영상) 쓸 수 있는 대본 추정(시각 있음)이 있을 때만
         대본 추정으로. 실측 끝이 있으면 그 구간을 지키고 그 안의 대사로만 장 번호를 본다 (#348 지원)
      ③ 실제 전환이 잡혔으면 쪽을 못 알아봐도 영상 구간 경계·slide_id(다시 돌아간 장)는 그대로 둔다 (#348 지원)
      ④ 못 알아본 구간은 그 구간 안(m.t − SCRIPT_PAGE_SLACK ≤ 첫 대사 < 다음 표시)에서 말하기 시작한 대본 장으로만 채운다
         → 장을 넘기고 몇 초 뒤에 말을 시작해도 앞 장 번호로 채우지 않음 (#348 은주·지원)
         전환 직전 1초 안의 대사는 앞·뒤 구간 어느 쪽 것인지 정할 수 있을 때만 한 번 쓴다 (_script_page_in)
         구간 끝은 다음 표시와 그 구간의 실측 끝(m.end, PPT가 사라진 시각) 중 이른 쪽 — slide_info와 같은 끝 (#348 지원)
      ⑤ 같은 slide_id(다시 돌아간 장)는 쪽이 갈리지 않게: 영상이 알아본 쪽이 있으면 그것을, 없으면 앞선 방문의 추정을 따르고,
         앞선 추정과 이번 대본 추정이 다르면 채우지 않는다 (#348 지원)
      ⑥ 채울 번호가 바로 앞·뒤 구간의 장 번호와 같으면 채우지 않는다 — 다른 장이라고 볼 근거가 없음 (#348 은주)
      채운 구간은 page_estimated=True. 근거가 없으면 그대로 None ("?")
    """
    if not video_marks:
        return timeline, None
    known = sorted((e for e in estimated or [] if e.get("t") is not None), key=lambda e: e["t"])
    marks = [dict(m) for m in video_marks]
    # 실측 끝(end)이 있으면 영상이 "여기까지 PPT가 보였다"를 잰 것이라 표시 하나여도 버리지 않는다 (#348 지원)
    if len(marks) == 1 and marks[0].get("page") is None and marks[0].get("end") is None and known:
        return timeline, "영상에서 발표 자료의 쪽을 알아보지 못해 장 구분은 대본으로 추정했습니다"
    # 같은 slide_id(영상에서 같은 장으로 본 구간)의 쪽: 영상이 직접 알아본 쪽이 있으면 그것이 기준 (어느 방문이든)
    confirmed = {m["slide_id"]: m["page"] for m in reversed(marks)
                 if m.get("slide_id") is not None and m.get("page") is not None}
    guessed = {}  # slide_id → 앞선 방문에서 대본 추정으로 채운 쪽
    ends = [_segment_end(marks, i) for i in range(len(marks))]
    # 대사 하나가 서로 떨어진(사이에 다른 구간이 낀) 쪽 미상 구간 여러 곳의 후보면 — 빠른 전환으로 짧은 구간이 끼었을 때 —
    # 어느 곳에도 쓰지 않는다 (#348 지원). 바로 이웃한 두 구간은 _script_page_in이 옆 구간 쪽으로 정한다
    claims = {}
    for i, m in enumerate(marks):
        if m.get("page") is None:
            for k, e in enumerate(known):
                if m["t"] - SCRIPT_PAGE_SLACK <= e["t"] < ends[i]:
                    claims.setdefault(k, []).append(i)
    shared = {k for k, segments in claims.items() if max(segments) - min(segments) > 1}
    for i, m in enumerate(marks):
        if m.get("page") is not None:
            continue
        page = _script_page_in(marks, i, ends[i], known, shared)
        sid = m.get("slide_id")
        if sid in confirmed:
            page = confirmed[sid]  # 영상이 알아본 쪽이 대본 추정보다 먼저 — 같은 장의 방문끼리 쪽이 갈리지 않게 (#348 지원)
        elif sid in guessed:
            # 앞선 방문도 추정이었음: 이번 추정이 없으면 앞선 것을 따르고, 서로 다르면 어느 쪽도 믿을 근거가 없어 보류
            page = guessed[sid] if page in (None, guessed[sid]) else None
        neighbors = {marks[j].get("page") for j in (i - 1, i + 1) if 0 <= j < len(marks)}
        if page is not None and page not in neighbors:
            m["page"] = page
            m["page_estimated"] = True
            if sid is not None:
                guessed.setdefault(sid, page)
    return {**timeline, "slides": marks}, None


def number_check_marks(timeline, video_marks):
    """슬라이드 숫자 대조(slide_check.check)에 넘길 장 표시 — 영상에서 찾은 원래 표시(채우기 전), 없으면 요청에 온 표시.

    pick_slide_marks가 대본 추정으로 채운 쪽(page_estimated)은 시간표용이다. slide_check는 page_estimated를 읽지 않아
    영상에서 확인하지 않은 장을 정식 숫자 비교로 셈 → 원래 표시를 넘긴다 (#348 지원)
    """
    return video_marks or timeline.get("slides")


def _segment_end(marks, i):
    """i번째 영상 구간의 끝 = 다음 표시와 이 구간의 실측 끝(PPT가 화면에서 사라진 시각) 중 이른 쪽 — slide_info가 자르는 끝과 같게 (#348 지원)"""
    end = marks[i + 1]["t"] if i + 1 < len(marks) else float("inf")
    if marks[i].get("end") is not None:
        end = min(end, marks[i]["end"])
    return end


def _script_page_in(marks, i, end, known, shared=frozenset()):
    """i번째 영상 구간 안에서 말하기 시작한 첫 대본 장 번호. 없거나 어느 구간 것인지 정할 수 없으면 None.
    shared: 서로 떨어진 쪽 미상 구간 여러 곳의 후보인 대사(known의 순번) — 만나면 정할 수 없어 None

    전환 직전 SCRIPT_PAGE_SLACK초 안의 대사는 앞·뒤 두 구간의 후보가 된다 (#348 지원). 그런 대사는 한 번만 쓴다:
      - 옆 구간의 쪽을 알고 그 쪽이 이 대사의 장과 같으면 → 옆 구간 것 (건너뜀)
      - 옆 구간의 쪽을 알고 다르면 → 이 구간 것
      - 옆 구간의 쪽을 모르면 → 정할 수 없음 (None, 뒤의 대사도 보지 않음)
    """
    m = marks[i]
    next_t = marks[i + 1]["t"] if i + 1 < len(marks) else None
    for k, e in enumerate(known):
        if not m["t"] - SCRIPT_PAGE_SLACK <= e["t"] < end:
            continue
        if k in shared:
            return None
        if e["t"] < m["t"] and i > 0:  # 앞 구간과 겹치는 대사
            other = marks[i - 1].get("page")
        elif next_t is not None and e["t"] >= next_t - SCRIPT_PAGE_SLACK:  # 뒤 구간과 겹치는 대사
            other = marks[i + 1].get("page")
        else:
            return e["n"]
        if other is None:
            return None
        if other != e["n"]:
            return e["n"]
    return None


def slide_info(timeline, duration, messages, findings, project, words=None):
    """슬라이드별 시간 표를 만든다: 언제 시작해 몇 초 썼나, 그 안에서 전달한 메시지, 고칠 점 수, 말하지 않은 슬라이드.

    입력: timeline (카메라 연습이면 slides = 넘긴 시각 기록, script = 대본), duration 길이(초),
          messages 메시지 판정, findings 구간 지적, project 발표 건(slide_titles, script_text), words 받아 적은 단어
    출력: [{"n", "title", "start", "end", "dur"(초), "messages": [전달한 메시지 id], "improve": 고칠 점 수,
           (추정했으면) "lines", "spoken", "estimated": True, (말하지 않은 슬라이드면) "skipped": True, start/end None}]
          슬라이드 정보가 전혀 없으면 None
    순서: ① 넘긴 시각 기록이 있으면 그것, 없으면(업로드 영상) 스크립트로 추정(script.slide_marks)
          ② 첫 표시가 0.5초보다 늦으면 1번 슬라이드를 0초부터로 ③ 슬라이드마다 구간을 잘라 메시지·지적을 센다
          ④ 추정이면 대사 줄 수·말한 줄 수를 붙이고 말하지 않은 슬라이드를 끼워 넣는다
    관련 기록: 구현기록 31(추정·skipped), 32(1번 슬라이드가 두 줄 나오던 버그 수정)
    """
    # ── 1) 슬라이드 시작 시각: 기록(카메라 연습) → 없으면 스크립트로 추정(업로드 영상)
    marks = sorted(timeline.get("slides") or [], key=lambda s: s["t"])
    est = None
    if not marks and words:
        # 업로드 영상: 넘긴 시각 기록이 없으니 스크립트 [슬라이드 N]으로 추정한다
        est = S.slide_marks(timeline.get("script") or (project or {}).get("script_text", ""), words)
        if est:
            marks = [{"n": e["n"], "t": e["t"]} for e in est if e["t"] is not None]
    if not marks:
        return None
    # ── 2) 첫 슬라이드는 0초부터 (인사말이 대본과 달라 첫 줄이 늦게 잡혀도)
    titles = [t.strip() for t in ((project or {}).get("slide_titles") or "").splitlines()]
    if marks[0]["t"] > 0.5:
        if marks[0].get("n", 1) == 1:
            marks = [{**marks[0], "t": 0.0}] + marks[1:]  # 1번 슬라이드는 처음부터 (인사말이 대본과 다를 수 있음)
        else:
            marks = [{"n": 1, "t": 0.0}] + marks
    # ── 3) 장별 발표 구간에서 메시지와 고칠 점을 센다. 빠르게 넘긴 구간은 제외한다.
    out = []
    for i, m in enumerate(marks):
        start = min(duration, m["t"])  # a video stream can outlast its audio track
        end = min(duration, marks[i + 1]["t"]) if i + 1 < len(marks) else duration
        if m.get("source") == "video" and "end" in m:
            end = min(end, m["end"])
        visit = m.get("n", i + 1)
        n = m.get("page") or visit
        title = titles[n - 1] if 0 < n <= len(titles) else ""
        identity = {}
        if m.get("source") == "video":
            identity = {"source": "video", "visit": visit, "page": m.get("page")}
            if "slide_id" in m:
                identity["slide_id"] = m["slide_id"]
            if m.get("page_estimated"):
                identity["page_estimated"] = True  # 영상에서 쪽을 못 알아봐 대본 추정 장 번호로 채움 (pick_slide_marks)
            if identity["page"] is None:
                title = ""
        out.append({**identity, "n": n, "title": title, "start": round(start, 1),
                    "end": round(end, 1), "dur": round(end - start, 1),
                    "messages": [c["id"] for c in (messages or {}).get("checks", [])
                                 if c["pass"] and c["t"] is not None and m["t"] <= c["t"] < end],
                    "improve": sum(1 for f in findings if f["type"] == "improve" and m["t"] <= f["start"] < end)})
    # ── 4) 추정한 경우: 대사 줄 수·말한 줄 수를 붙이고, 말하지 않은 슬라이드를 번호 순서에 끼워 넣는다
    if est:
        info = {e["n"]: e for e in est}
        for o in out:
            # 2)에서 끼워 넣은 1번처럼 스크립트에 없는 슬라이드는 대사 수를 모른다(예전엔 KeyError, 구현기록 45)
            e = info.get(o["n"], {})
            o["lines"], o["spoken"], o["estimated"] = e.get("lines", 0), e.get("spoken", 0), True
        # 대사를 하나도 말하지 않은 슬라이드 = 빠뜨린 슬라이드 의심 (이미 표에 있는 번호는 두 번 넣지 않음)
        have = {o["n"] for o in out}
        for e in est:
            if e["skipped"] and e["n"] not in have:
                out.append({"n": e["n"], "title": titles[e["n"] - 1] if 0 < e["n"] <= len(titles) else "", "start": None,
                            "end": None, "dur": 0, "messages": [], "improve": 0, "lines": e["lines"], "spoken": 0,
                            "estimated": True, "skipped": True})
        out.sort(key=lambda o: o["n"])
    return out


def slide_totals(slides):
    groups = {}
    for slide in slides or []:
        if "slide_id" not in slide:
            continue
        group = groups.setdefault(slide["slide_id"], {
            "slide_id": slide["slide_id"], "page": slide["page"], "visits": [],
            "dur": 0.0, "word_count": 0, "syllable_count": 0, "speech_sec": 0.0,
        })
        group["visits"].append(slide["visit"])
        for key in ("dur", "word_count", "syllable_count", "speech_sec"):
            group[key] += slide[key]
    for group in groups.values():
        group["dur"] = round(group["dur"], 1)
        group["speech_sec"] = round(group["speech_sec"], 2)
        group["spm"] = round(60 * group["syllable_count"] / group["speech_sec"]) if group["speech_sec"] else None
    return list(groups.values())


def expert_notes(prev):
    """지난 회차 전문가(팀원) 채점: AI와 1점 이상 다른 항목(kind=item)과 시점 메모(kind=note) (검토 R1).

    입력: prev {"report": 지난 회차 리포트, "ratings": [팀원 채점 {scores, reasons, notes}]}
    출력: [{"kind": "item"/"note", "item", ("t"), "text": 화면 문장}] 최대 10개
    기준값: AI와 1점 이상 차이 나는 항목만 / 최대 10개 — 근거 기록 없음
    """
    if not prev or not prev.get("ratings"):
        return []
    rep, out = prev["report"], []
    for r in prev["ratings"]:
        for k, h in r.get("scores", {}).items():
            it = rep["items"].get(k)
            if not it or it.get("score") is None:
                continue
            if abs(it["score"] - h) >= 1:
                why = r.get("reasons", {}).get(k, "")
                out.append({"kind": "item", "item": k, "text": f"{it['label']}: 전문가 {h}점, AI {it['score']}점" + (f" — {why}" if why else "")})
        for n in r.get("notes", []):
            label = rep["items"].get(n.get("item"), {}).get("label", n.get("item"))
            out.append({"kind": "note", "item": n.get("item"), "t": float(n.get("t", 0)),
                        "text": f"{n.get('t', 0):.0f}초 {label} {'잘함' if n.get('tag') == 'good' else '고칠 점'}: {n.get('text', '')}"})
    return out[:10]


def item_followup(note, prev_report, items):
    """항목 점수 의견은 LLM이 아니라 측정값 비교로 본다. 전문가는 'AI 점수가 후하다'고 했으니 AI 점수는 근거가 될 수 없다.
    같은 음성을 다시 넣었더니 LLM이 'AI 점수가 만점이라 나아짐'이라고 답한 일이 있었다 (구현기록 20).

    입력: note 전문가 의견(kind=item), prev_report 지난 리포트, items 이번 항목 점수
    출력: {"note", "status": "바뀜"/"그대로", "reason"}. "나아짐"이라고 단정하지 않는다(결정기록 8)
    기준값: 측정값이 지난번보다 5% 넘게 바뀌면 "바뀜" (구현기록 20, 값 자체의 근거는 없음)
    """
    before = {p["metric"]: p for p in prev_report["items"].get(note["item"], {}).get("parts", [])}
    changed = []
    for p in items.get(note["item"], {}).get("parts", []):
        b = before.get(p["metric"])
        if not b or b["value"] is None or p["value"] is None:
            continue
        base = max(abs(b["value"]), 1e-6)
        if abs(p["value"] - b["value"]) / base > 0.05:
            changed.append(f"{p['label']} {b['value_text']} → {p['value_text']}")
    if changed:
        return {"note": note["text"], "status": "바뀜", "reason": "측정값이 바뀜: " + ", ".join(changed) + ". 나아졌는지는 다시 채점해서 확인하세요"}
    return {"note": note["text"], "status": "그대로", "reason": "이 항목의 측정값이 지난번과 거의 같음 (5% 이내)"}


def note_followup(note, prev_report, sents):
    """시점 메모 의견: 지난 회차의 그 시점 앞뒤 문장을 이번 회차의 같은 대사와 맞대 본다 (LLM 안 씀).
    LLM은 지난 회차에 그 시점에서 무슨 말을 했는지 몰라서, 같은 음성을 넣어도 '나아짐'이라고 답했다 (구현기록 20).

    입력: note 시점 메모(t 초), prev_report 지난 리포트, sents 이번 문장 목록
    출력: {"note", "status": "그대로"/"바뀜"/"확인 불가", "t": 이번 회차의 그 대사 시각, "reason"}
    기준값: 메모 시점 ±8초 문장, 평균 유사도 90% 이상이면 "그대로" (구현기록 20)
    """
    from .script import _similarity
    before = [x for x in prev_report.get("transcript", []) if note["t"] - 8 <= x["start"] <= note["t"] + 8]
    if not before:
        return {"note": note["text"], "status": "확인 불가", "reason": "지난 회차에서 그 시점의 문장을 찾지 못함"}
    pairs = []
    for b in before:
        best = max(sents, key=lambda x: _similarity(b["text"], x["text"]), default=None)
        if best:
            pairs.append((b, best, _similarity(b["text"], best["text"])))
    if not pairs:  # 이번 회차 문장이 없으면 맞댈 것이 없다(예전엔 0으로 나누기, 구현기록 45)
        return {"note": note["text"], "status": "확인 불가", "reason": "이번 회차에 받아 적은 문장이 없음"}
    sim = sum(p[2] for p in pairs) / len(pairs)
    if sim >= 0.9:
        return {"note": note["text"], "status": "그대로", "t": pairs[0][1]["start"],
                "reason": f"그 부분을 지난번과 거의 같게 말함 (문장 유사도 {sim:.0%}, 이번 {pairs[0][1]['start']:.0f}초)"}
    b, x, _ = pairs[0]
    return {"note": note["text"], "status": "바뀜", "t": x["start"],
            "reason": f"지난번 \"{b['text'][:40]}\" → 이번({x['start']:.0f}초) \"{x['text'][:40]}\". 나아졌는지는 다시 채점해서 확인하세요"}


def coach_materials(strategy, messages, cross):
    """코칭 LLM과 예상 질문에 넘길 재료 문장을 모은다 (꼬리 질문 담당 팀원에게도 이 재료를 넘긴다).

    입력: strategy 발표 전략(risks), messages 메시지 판정, cross 숫자 대조
    출력: 문장 목록 — 전략의 위험한 곳 최대 5개, 빠뜨린 메시지, 제안서와 다르게 말한 숫자("틀림") 최대 3개,
          RFP와 다르게 말한 숫자("질문 나올 수 있음") 최대 3개
    제안서와 다른 숫자 (구현기록 131, QM1 ①): 예전엔 RFP와 다른 숫자만 넣어서 데모의 "하루 300통 ↔ 제안서 370통"이
      재료로 가지 않았다 → "어느 숫자가 맞습니까?" 질문이 나온다는 보장이 없었음. 평가위원이 가장 먼저 짚을 곳이라
      (말과 제안서가 어긋남) RFP 차이보다 앞에 둔다. 각 3개 상한은 RFP 쪽 예전 값과 맞춤(근거 기록 없음)
    보류한 숫자는 넣지 않는다: kind가 "확인해 보세요"·"고쳐 말함 — 확인해 보세요"·"판정 불가 — 사람 확인"이면 받아 적기
      오류이거나 발표자가 바로 고친 것일 수 있어, 그걸로 질문을 만들면 근거 없는 질문이 된다 (crosscheck.SURE_STATUSES만).
      고쳐 말함은 철회한 앞 값에만 붙고, 고친 뒤 값은 문서와 대조해 "틀림"이면 재료에 들어간다 (구현기록 167)
    """
    m = [f"위험한 곳: {r['text']} ({r.get('why', '')})" for r in (strategy or {}).get("risks", [])][:5]
    m += [f"이번 발표에서 빠뜨린 메시지 {c['id']}: {c['text']}" for c in (messages or {}).get("checks", []) if not c["pass"]]
    sure = [x for x in (cross or {}).get("mismatches", []) if x.get("kind") in crosscheck.SURE_STATUSES]
    # 제안서가 없으면 "우리 문서"는 발표 자료·스크립트(cross["ours"]) — 재료 문장에도 실제 문서 이름을 쓴다
    ours = (cross or {}).get("ours") or "제안서"
    m += [f"{ours} \"{x['doc'][:80]}\"에는 '{x['doc_frag']}'인데 발표에서는 '{x['said']}'"
          f"({int(x['t'] // 60)}분 {int(x['t'] % 60)}초)" for x in sure if x["source"] == "제안서"][:3]
    m += [f"발표에서 '{x['said']}'라고 말했지만 RFP에는 \"{x['doc']}\"" for x in sure if x["source"] == "RFP"][:3]
    return m


def talk_seconds(events, duration):
    """분당 횟수의 분모(초) = 첫 말 ~ 마지막 말 구간(audio events.speech_window). 없으면(옛 리포트) 녹화 길이 (구현기록 218)."""
    sw = (events or {}).get("speech_window") or {}
    if sw.get("start") is not None and sw.get("end") is not None:
        return max(sw["end"] - sw["start"], 1.0)
    return duration


def scored_hesitations(events, rubric):
    """점수에 넣는 문장 중간 멈춤 = 쉼 맥락이 pause_skip_contexts(끝인사 뒤 등)가 아닌 것 (구현기록 218).

    왜: 구간 지적(find_segments)은 끝인사 뒤 쉼을 빼는데 hesitation_per_min은 그 쉼까지 세서, 화면에 안 보이는 멈춤으로 감점됐다
    """
    skip = set(rubric.get("segments", {}).get("pause_skip_contexts") or [])
    return [h for h in (events or {}).get("hesitations", []) if h.get("context") not in skip]


def apply_restarts(metrics_raw, events, findings_raw, rs, duration, exclude, rubric=None):
    """'잠깐, 다시' 구간을 점수에서 뺄지 정해 적용한다 (기본은 안 뺀다, 기준표 1.1·구현기록 216).

    입력: metrics_raw 원래 지표, events 소리 사건(군말·멈춤), findings_raw 원래 구간 지적,
          rs 다시 하기 구간 목록, duration 분당 횟수 분모(초, talk_seconds), exclude 뺄지, rubric 있으면 쉼 맥락으로 거른 멈춤만 셈
    출력: (지표, 구간 지적, {"fillers", "hesitations", "seconds"} 뺀 양). 안 빼면 원래 것을 복사해 그대로
    """
    if exclude and rs:
        ev = {**events, "hesitations": scored_hesitations(events, rubric)} if rubric else events
        return restarts.exclude(metrics_raw, ev, findings_raw, rs, duration)
    return dict(metrics_raw), list(findings_raw), {"fillers": 0, "hesitations": 0, "seconds": 0}


# 화면용 단계 코드 (GET /api/jobs/{id}의 stage, 구현기록 87). 팀 프론트 요청(11/20): "분석 중" 모달의 3단계 표시용.
# step(단계 문장)은 모델 이름·오류 메시지가 섞여 화면에 못 쓰므로 바뀌지 않는 코드를 따로 준다.
#   QUEUED 앞 분석을 기다림(server._start) → TRANSCRIBING 영상 받기·소리 읽기·받아 적기
#   → MEASURING 말·몸·대본 지표 → REPORTING AI 판정·점수·코칭·리포트 만들기
# %는 주지 않는다: 시간 대부분이 REPORTING의 LLM이라 단계 수로 매기면 끝에서 오래 멈춘다(진행기록 372)
STAGES = ("QUEUED", "TRANSCRIBING", "MEASURING", "REPORTING")


# 단계별 시간을 재는 시계. 시험에서 가짜 시계로 바꿀 수 있게 모듈 이름으로 둔다(tools/test_stage_timing.py)
_now = time.monotonic


class StageTimer:
    """리포트 timing(초)을 재는 도구 — #121 리뷰(지원) 반영.
    규칙: ① 모든 단계를 한 시계(time.monotonic, 시스템 시각이 바뀌어도 거꾸로 안 감)로 직접 잰다
          ② 반올림은 리포트에 넣을 때(result) 한 번만 — 앞 단계의 반올림 값을 빼서 다음 단계를 구하지 않는다
             (예전 audio = 누적 - 반올림한 stt라 같은 시간이 걸려도 0.1초씩 달라질 수 있었다)
          ③ total은 analyze 들어온 때부터 result를 부른 때(return 직전)까지 — 리포트를 묶은 뒤 도는 말버릇·인상까지 포함
             (예전엔 리포트를 묶을 때 total을 확정해 habits가 빠졌다: 12.4 + 1.6 + 0.9 > total 14.0)
    total은 엔진 analyze 안의 시간만이다(영상 받기·작업 줄 대기·브라우저 감지는 밖)"""

    def __init__(self):
        self.t0 = _now()
        self.raw = {}
        self._open = {}

    def start(self, name):
        self._open[name] = _now()

    def stop(self, name):
        self.raw[name] = self.raw.get(name, 0.0) + (_now() - self._open.pop(name))

    def result(self):
        out = {k: round(v, 1) for k, v in self.raw.items()}
        out["total"] = round(_now() - self.t0, 1)
        return out


def analyze(media: Path, timeline: dict, title: str, live_alerts=None, use_llm=True, log=print, words=None,
            project=None, prev=None, reuse_words=False, live=None, stage=None, video_seconds=None):
    """리허설 하나를 처음부터 끝까지 분석해 리포트 하나를 만든다. 엔진의 중심 함수.

    words를 주면(사람이 고친 SRT) 전사를 건너뛴다. timeline["context"]는 발표자가 고른 상황 목록.
    project: 발표 건 (server가 timeline["project_id"]로 읽어 넘김). prev: {"report": 지난 회차, "ratings": [채점]}.

    입력:
      media 영상·음성 파일 경로, timeline 브라우저가 올린 감지 결과(frames 0.1초마다, script, context, slides, alerts …),
      title 발표 제목, live_alerts 실시간 알림, use_llm False면 AI 단계 전부 건너뜀(규칙 점수만),
      log 진행 상황 출력 함수, words 미리 있는 단어 목록, reuse_words True면 words를 "이전 분석의 전사"로 보고 SRT 경고를 안 붙임
      live 녹화 중 실시간 받아 적기 {"words", "covered"} (2단계 A, 결정기록 23): 그 단어를 쓰고 빠진 말소리 구간만 다시 받아 적음
      stage 단계 코드(STAGES)를 받는 함수. server가 작업 상태의 stage 칸에 넣는다. None이면 안 부름 (구현기록 87)
    출력: 리포트 딕셔너리 (total 종합, items 항목 점수, metrics 지표, findings 구간 지적, messages, slides, time,
          crosscheck 숫자, terms 용어, goals 다음 목표, goal_results 지난 목표 판정, warnings 주의할 점, timing 걸린 시간,
          coverage 배점 커버리지(coverage.build), registry 4축 사실 레지스트리(registry.build) — 둘 다 발표 건이 없으면 null …)
    실패해도 리포트는 나온다: AI 단계가 실패하면 경고만 남기고 규칙 점수로 낸다
    """
    timer = StageTimer()  # total은 여기부터(준비 단계 포함)
    # ── 준비: 이번 기준표(상황·메시지 반영), 대본이 없으면 발표 건 스크립트
    context = [c for c in scoring.CONTEXTS if c in (timeline.get("context") or [])]
    rubric = rubric_for(context, project)
    timeline = with_project_script(timeline, project)  # 발표 건의 스크립트를 쓴다 (결정기록 13)
    # ── ③ 받아 적기 (Whisper). 단어마다 시작·끝 시각이 붙는다
    timer.start("stt")  # 받아 적기 = 소리 읽기 + 전사(SRT·이전 전사 재사용이면 소리 읽기만)
    stage = stage or (lambda _s: None)  # 도구(remotion·reanalyze 등)는 stage를 안 넘긴다
    stage("TRANSCRIBING")
    log("음성 읽는 중")
    if video_seconds is not None:
        timeline = timeline_schema.normalize(timeline, video_seconds, stored=True)
    wav = A.load_audio(media)
    if video_seconds is None:
        timeline = timeline_schema.normalize(timeline, len(wav) / A.SR, stored=True)
    # words: 사람이 고친 SRT(srt=True), 또는 이전 분석의 전사를 그대로 다시 쓰기(reuse_words, 발표 건만 바꿔 재채점)
    srt = words is not None and not reuse_words
    live_gaps = None
    dropped_segments = A.DropLog()
    A.stt_used_reset()
    if words is None and live and live.get("covered"):
        log("실시간 받아 적기 이어 쓰기 (빠진 구간만 다시)")
        words, live_gaps = A.fill_live_gaps(wav, live.get("words") or [], log=log, dropped_segments=dropped_segments)  # covered는 "녹화 중 받아 적기를 썼다"는 표시로만
    if words is None:
        log(f"전사 중 (Whisper {A.STT_MODEL})")
        words = A.transcribe(wav, prompt=A.stt_prompt(project) if A.STT_TERMS else None,
                             dropped_segments=dropped_segments)
    timer.stop("stt")
    # 녹화 맨 앞 점검 대화("마이크가 안 켜진 거 아니에요?")는 발표가 아니라 채점에서 뺀다(12/2 지원 님, 운영 회차 13 — 구현기록 204).
    # 단어를 여기서 빼서 뒤의 모든 지표·AI 판정·리포트 전사가 발표 부분만 본다. 뺀 문장은 report.pre_talk에 남긴다
    pre_start, pre_sents = pretalk.split(
        [{"start": s[0]["start"], "end": s[-1]["end"], "text": " ".join(w["word"] for w in s)} for s in A.sentences(words)])
    if pre_sents:
        words = pretalk.drop_before(words, pre_start)
    # 발표 시작 시각: 소리·몸 지표와 분당 횟수도 이 뒤만 센다(영상 시각은 원래 좌표 그대로) — #236 재리뷰 7 P2, 구현기록 215
    talk0 = pre_start if pre_sents else 0.0

    # ── ④ 말 지표 (속도·멈춤·군말·크기·말끝·억양)
    stage("MEASURING")
    log("음성 특징 계산 중")
    # 단계별 시간(초): 소리·몸·대본·AI 판정을 따로 남긴다 (피드백대응 C5 "지연의 당위성", 고도화 28번, 구현기록 111·123)
    # 예전엔 stt·llm(코칭)만 있어서 리포트가 늦을 때 어느 단계 때문인지 몰랐다
    timer.start("audio")
    levels = A.voiced_mask(wav, start=talk0)
    prosody = {"pitch_range_st": None}
    am, aser, aev, dur = A.analyze_audio(wav, words, rubric, script=timeline.get("script"), levels=levels, prosody=prosody,
                                         start=talk0)
    timer.stop("audio")
    # ── ⑤ 몸 지표 (시선·흔들림·손짓·얼굴 만지기·미소), 얼굴이 안 보이면 판단 보류
    log("모션 지표 계산 중")
    timer.start("motion")
    frames = timeline.get("frames") or []
    mm, mser, mev, warnings = motion.analyze_motion(frames, rubric, dur, start=talk0)
    if timeline.get(timeline_schema.ADJUSTED):
        warnings.append(timeline_schema.WARNING)
    timer.stop("motion")
    deck = deck_messages.parse_slides_text((project or {}).get("slides_text") or "", (project or {}).get("slide_titles"))
    empty_pages = [str(s["n"]) for s in deck if not s["text"]]
    if empty_pages:
        warnings.append("발표 자료에서 본문 글자를 읽지 못한 장: " + ", ".join(empty_pages))
    # ── ⑥ 스크립트: 대본 줄을 말했나, 태그 동작을 제때 했나
    log("대본 태그 판정 중")
    timer.start("script")
    script, gesture_events, sm = S.analyze_script(timeline.get("script", ""), words,
                                                  [f for f in frames if f["t"] >= talk0 - 1e-6], dur)
    timer.stop("script")
    metrics_raw = {**am, **mm, **sm}
    # 점수를 읽을 때 주의할 점 (리포트 맨 위 경고)
    if srt:
        warnings.append("전사문: 사람이 고친 SRT 자막을 사용 (단어 시각은 자막 줄을 나눈 근사값, 발음 명료도는 측정 안 함)")
    if live_gaps:
        warnings.append("전사문: 녹화 중 받아 적은 것을 사용, 서버에 오지 않은 말소리 구간을 다시 받아 적음 — "
                        + ", ".join(f"{a:.0f}~{b:.0f}초" for a, b in live_gaps[:8]) + (" …" if len(live_gaps) > 8 else ""))
    if timeline.get("script") and frames and not any("g" in f for f in frames):
        warnings.append("이 영상은 제스처 종류 감지 이전 버전으로 녹화되어 대본 태그를 판정할 수 없음")
    if timeline.get("fast_file"):
        warnings.append("영상 파일 빠른 분석: 재생하지 않고 0.1초 간격으로 장면을 감지함 (실시간 알림 없음)")
    speech_sec = A.speaking_time(words)[0] if words else 0
    talk_dur = dur - pre_start if pre_sents else dur  # 발표 길이(녹화 앞 점검 대화 뺌) — 제한 시간·시간 목표용
    score_hold = pretalk.hold(speech_sec)  # 발표 말소리가 MIN_SPEECH_SEC보다 짧으면 총점 보류(구현기록 204)
    if pre_sents:
        warnings.append(f"녹화 앞 점검 대화 {len(pre_sents)}문장({pre_start:.0f}초까지)은 발표가 아니라 채점에서 뺐습니다")
    if score_hold:
        warnings.append(f"{pretalk.HOLD_MESSAGE} — 발표 말소리 {speech_sec:.0f}초(총점은 {pretalk.MIN_SPEECH_SEC:.0f}초 이상일 때 냄), 종합 점수는 측정 보류")
    if speech_sec < 0.3 * talk_dur:
        warnings.append(f"말소리가 {speech_sec:.0f}초뿐이라 음성 지표 신뢰도가 낮음 (마이크 확인)")

    # 문장 단위로 묶기(AI 판정·숫자 대조·회차 비교가 문장을 본다), '잠깐, 다시' 구간 찾기
    sents = [{"start": s[0]["start"], "end": s[-1]["end"], "text": " ".join(w["word"] for w in s)}
             for s in A.sentences(words)]
    rs = restarts.detect(sents)
    # '다시' 구간 빼기는 기본 끔(기준표 1.1, 구현기록 216): 켜 두면 "다시 하겠습니다"라고 말할 때마다 그 앞 실수가 점수에서 빠져 후해진다.
    # 사람 채점(12/1)에서 더듬기·되풀이 3곳을 사람은 감점했다. 앱은 이 값을 안 보내므로 엔진 기본값이 곧 동작. 엔진 화면 스위치로 켤 수 있다
    exclude = timeline.get("exclude_restarts", False)
    pause_context.annotate(aev, sents)  # 긴 쉼마다 끝난 뒤·처음부터 다시·전환·그냥 쉼 (구현기록 180)
    # 분당 멈춤은 구간 지적과 같은 멈춤만 센다(끝인사 뒤 쉼 등은 빼고, 분모는 말한 구간) — 구현기록 218
    if metrics_raw.get("hesitation_per_min") is not None:
        metrics_raw["hesitation_per_min"] = len(scored_hesitations(aev, rubric)) / (talk_seconds(aev, talk_dur) / 60)
    # 슬라이드 쪽 보기마다 그동안 말한 비율(구현기록 181): "보며 말했어요"는 실제로 말했을 때만 (단어 시각으로)
    for lk in ((mev.get("slide") or {}).get("looks") or []):
        span = max(lk["end"] - lk["start"], 1e-6)
        said = sum(max(0.0, min(w["end"], lk["end"]) - max(w["start"], lk["start"])) for w in words)
        lk["speech_ratio"] = round(min(said / span, 1.0), 2)
        lk["speech_sec"] = round(min(said, span), 1)  # 돌린 시간 중 실제로 말한 초 — 문구는 이것을 따로 쓴다(구현기록 183)

    # ── ⑦ AI 판정: 꼭 전달할 메시지를 말했나(3번 물어 다수결, 인용은 코드가 확인), 구성 체크, 용어 점검
    # 여기부터 끝(점수·코칭·리포트 조립)까지 REPORTING. LLM을 안 써도(use_llm False) 같은 단계로 본다
    stage("REPORTING")
    # 세 단계는 서로의 결과를 쓰지 않는다 → LLM_PARALLEL=stages|all이면 동시에 (judge_all, 구현기록 82)
    msgs_in = project_messages(project)
    term_list = list(dict.fromkeys(((project or {}).get("strategy") or {}).get("terms", [])
                                   + [t for t in ((project or {}).get("terms") or "").split(",") if t.strip()]))
    # [E3] 용어를 아무도 안 넣었으면(팀 앱은 terms·전략을 안 보냄) RFP에서 코드로 찾은 후보로 용어 점검(RC6). 리포트 terms.auto = 찾은 원문
    auto_terms = [] if term_list else strategy.auto_terms((project or {}).get("rfp_text", ""))
    term_list = term_list or [x["term"] for x in auto_terms]
    if use_llm:  # judge 칸은 LLM을 쓸 때만 생긴다
        timer.start("judge")  # 메시지·구성·용어 AI 판정(코칭은 llm)
        messages, structure, terms = judge_all(sents, msgs_in, rubric, dur, title, term_list, warnings, log, words=words)
        timer.stop("judge")
    else:
        messages, structure, terms = None, None, None
    if terms and auto_terms:  # [E3]
        terms["auto"] = auto_terms
    structure = merge_messages(structure, messages, rubric, warnings)  # S1 자리에 메시지 전달 비율 (구현기록 216)
    if structure:
        metrics_raw["structure_rate"] = structure["rate"]

    # ── ⑧ 점수·구간 지적: 10초마다 규칙에 걸리는 곳 → '다시' 구간 빼기 → 지표 점수 → 항목 점수
    findings_raw = scoring.find_segments(aev, mev, dur, rubric)
    metrics, findings, removed = apply_restarts(metrics_raw, aev, findings_raw, rs, talk_seconds(aev, talk_dur), exclude, rubric)
    items = scoring.score_items(metrics, rubric)
    attach_structure(items, structure)

    # ── ⑥(이어서) 숫자 대조(규칙)와 용어 점검(AI + 코드 확인)
    cross = None
    # 우리 문서 = 제안서, 없으면 발표 자료 + 스크립트 (말한 숫자가 우리 문서와 다르면 실수)
    ours = (project or {}).get("proposal_text") or "\n".join(
        x for x in ((project or {}).get("slides_text", ""), (project or {}).get("script_text", "")) if x)
    if project and (ours or project.get("rfp_text")):
        # words: 숫자 단어의 받아 적기 확신값으로 "판정 불가" 상태를 정할 때 (구현기록 131)
        cross = crosscheck.check_numbers(sents, ours, project.get("rfp_text", ""), words=words)
        if cross is not None and not project.get("proposal_text"):
            cross["ours"] = "발표 자료·스크립트"

    # ── ⑨ AI 코칭: 항목 설명·다음 리허설·종합 평가. 점수는 ±1까지만, 규칙 지표를 이유로 한 조정은 버림(구현기록 33)
    experts = expert_notes(prev)
    coach = {"summary": "", "questions": [], "number_check": [], "expert_followup": [], "model": None}
    if use_llm:
        log(f"LLM 코칭 작성 중 ({llm.LLM_MODEL})")
        timer.start("llm")
        # 전문가 의견은 코칭 문장의 참고로만 넘긴다. "나아졌나" 판정은 코드가 한다 (item_followup, note_followup)
        extra = {"materials": coach_materials((project or {}).get("strategy"), messages, cross),
                 "expert_items": [e["text"] for e in experts]}
        if project:
            extra["personas"] = [p["name"] for p in qa.panel(project.get("bid_type", "모름"), project.get("domain"))[0]]
        try:
            coach = llm.coach(items, findings, sents, title, extra=extra, warn=warnings)
        except Exception as e:  # LLM이 꺼져 있어도 규칙 점수 리포트는 나온다
            warnings.append(f"LLM 단계 실패, 규칙 점수만 표시: {e}")
        timer.stop("llm")

    video_marks = []
    if timeline.get("slide_video") and not timeline.get("slides"):
        log("영상 슬라이드 전환 확인 중")
        timer.start("slide_video")
        try:
            refs = (project or {}).get("slide_visual_refs") or []
            if len(refs) == len(deck):
                for page, ref in zip(deck, refs):
                    page["visual_ref"] = ref
            video_marks = slide_video.detect(media, dur, deck, retain_ocr=slide_check.enabled())
            for mark in video_marks:
                mark["source"] = "video"
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            warnings.append(f"영상 슬라이드 감지를 완료하지 못했습니다: {exc}")
        finally:
            timer.stop("slide_video")  # OCR 시간 초과·실패도 포함
    # 쪽을 못 알아본 구간은 대본 추정 장 번호로, 하나도 못 알아봤으면 대본 추정으로 (막대 숫자 = PPT 장 번호)
    estimated = (S.slide_marks(timeline.get("script") or (project or {}).get("script_text", ""), words)
                 if video_marks and words else [])
    slide_timeline, slide_warning = pick_slide_marks(timeline, video_marks, estimated)
    if slide_warning:
        warnings.append(slide_warning)
    slides = slide_info(slide_timeline, dur, messages, findings, project, words)
    for slide in slides or []:
        if slide["start"] is None:
            continue
        slide.update(A.slide_speech(words, slide["start"], slide["end"], levels[1]))

    # ── ⑩ 리포트로 묶기
    report = {
        # 맨 위 칸: 백엔드가 비동기로 받아 저장할 때 쓴다 (팀 요청 3절, 구현기록 35). 실패 리포트는 server._run이 따로 쓴다
        "schemaVersion": SCHEMA_VERSION, "status": "DONE", "error": None, "attemptId": timeline.get("attempt_id"),
        "title": title, "created": clock.now(),
        "duration": round(dur, 1), "rubric_version": score_version(rubric, live_gaps is not None, exclude), "context": context,
        "score_conditions": score_conditions(rubric, live_gaps is not None, exclude),
        "project_id": (project or {}).get("id"),
        "models": {"stt": "사람이 고친 SRT 자막" if srt else f"faster-whisper {A.STT_MODEL}"
                   + (" (녹화 중 15~30초 조각 + 빠진 구간 다시)" if live_gaps is not None else ""),
                   "stt_device": None if (srt or reuse_words) else A.stt_used(),  # 실제로 받아 적은 곳, 다시 안 했으면 None
                   "stt_prompt": None if (srt or reuse_words) else (A.stt_prompt(project) if A.STT_TERMS else A.FILLER_PROMPT),
                   "vision": timeline.get("vision", "MediaPipe Face/Pose Landmarker"),
                   "llm": coach["model"] or (llm.LLM_MODEL if (messages or structure) else None),
                   "llm_provider": llm.PROVIDER, "llm_votes": llm.VOTES},
        # 총점 보류(score_hold)면 total·total_100은 null — 항목 점수는 남기되 종합은 내지 않는다(구현기록 204)
        "total": None if score_hold else scoring.total(items, rubric),
        "score_hold": score_hold,
        "pre_talk": {"end": round(pre_start, 1) if pre_sents else None, "sentences": pre_sents},
        "total_items": scoring.total_items(items, rubric),  # 회차 비교에서 같은 항목으로 낸 총점끼리만 잇는 데 (형식 1.3)
        # 100점 칸과 "몇 개 항목으로 낸 총점" (형식 1.4, 결정기록 29). 엔진 점수는 1~5 그대로, 화면에 무엇을 보일지는 프론트가 고름
        "total_100": None if score_hold else scoring.total_100(scoring.total(items, rubric)),
        "total_basis": scoring.total_basis(items, rubric),
        "items": scoring.add_score_100(items),  # 항목별 100점 칸(형식 1.4). 측정 규칙에 따른 점수 (구현기록 100)
        "metrics": metric_view(metrics, rubric), "metrics_raw": metrics_raw,
        "findings": findings, "findings_raw": findings_raw,
        "summary": coach["summary"], "questions": coach["questions"],
        "number_check": coach["number_check"],
        "expert_followup": [item_followup(e, prev["report"], items) if e["kind"] == "item"
                            else note_followup(e, prev["report"], sents) for e in experts],
        "expert_notes": [e["text"] for e in experts], "warnings": warnings,
        "series": {**aser, **mser}, "events": {**aev, **mev, "gesture_types": gesture_events},
        "script": script, "face": face_summary(frames),
        # 이번 분석에서 Whisper 필터가 실제로 보고한 제외 구간. SRT 입력에서는 새 기록이 없다.
        "transcript": sents, "words": words, "dropped_segments": dropped_segments.result(),
        "restarts": {"list": rs, "excluded": bool(exclude), "removed": removed},
        "messages": messages, "crosscheck": cross, "terms": terms,
        # 제한 시간은 점검 대화를 뺀 발표 길이로(#236 지원 님 리뷰 P2). messages_at 등 시각은 영상 시각 그대로
        "time": time_info(project, talk_dur, messages),
        "talk_duration": round(talk_dur, 1),
        "slides": slides, "slide_totals": slide_totals(slides),
        "live_alerts": live_alerts or timeline.get("alerts", []),
        "timing": None,  # 맨 끝(return 직전)에 채운다 — total에 뒤 단계(말버릇·인상)까지 넣으려고
    }
    # 구간 지적마다 슬라이드 번호 (슬라이드 정보가 없으면 null)
    scoring.attach_slides(report["findings"], report["slides"])
    scoring.attach_slides(report["findings_raw"], report["slides"])
    # 구간 지적마다 그 구간에 말하던 문장 — 질의응답이 그 순간을 묻는 질문 재료(#300, 형식 1.8 칸 추가)
    scoring.attach_quotes(report["findings"], sents)
    scoring.attach_quotes(report["findings_raw"], sents)
    # [J1] 대본 추정이나 리포트가 채워 넣은 첫 장을 제외하고 실제 전환 기록만 사용한다.
    if slide_check.enabled():
        report["slide_number_checks"] = None
        try:
            report["slide_number_checks"] = slide_check.check(
                project, sents, words, number_check_marks(timeline, video_marks), dur, video_source=bool(video_marks),
                reread=lambda times: slide_video.reread_number_frames(media, dur, times))
        except Exception as exc:  # 선택 지표의 실패는 기본 리포트에 영향을 주지 않는다.
            warnings.append(f"슬라이드 숫자 대조를 완료하지 못했습니다 ({type(exc).__name__}).")
    # 배점 커버리지(report.coverage)·4축 레지스트리(report.registry) — 차별점 ③, 구현기록 139
    # 슬라이드 시간표(report["slides"])로 평가 항목별 발표 시간을 재므로 리포트를 묶은 뒤에 한다. 발표 건이 없으면 두 칸 모두 null.
    # 칸만 더한다(형식 1.8에 포함). 질문 재료(아래 QM.build)가 이 결과를 읽으므로 먼저 만든다. 실패해도 리포트는 나온다(경고만)
    report["coverage"], report["registry"] = None, None
    if project:
        timer.start("coverage")
        basis = None
        try:
            if (project.get("rfp_text") or "").strip() or (project.get("score_items") or "").strip():
                basis = strategy.rfp_basis(project.get("rfp_text") or "", project.get("strategy"), project.get("score_items"))
            report["coverage"] = coverage.build(project, sents, words, messages, report["slides"], dur, use_llm=use_llm,
                                                warn=warnings, basis=basis)
        except Exception as e:
            warnings.append(f"배점 커버리지 계산 실패: {e}")
        try:
            report["registry"] = registry.build(project, sents, words, messages, cross, basis)
        except Exception as e:
            warnings.append(f"사실 레지스트리 만들기 실패: {e}")
        timer.stop("coverage")
    # 규정 점검 RC1~RC6 (형식 1.8, 구현기록 140·141, 결정기록 35): 규칙 코드만(LLM 없음), 점수에 안 넣음 — total·items와 무관.
    # 발표 건이 없으면 None(숫자 대조와 같은 규칙). duration은 report.time과 같은 값이라 두 칸의 넘긴 초가 같다
    report["rule_checks"] = rules.check_all(project, sents, dur, terms=terms, start=pre_start if pre_sents else 0.0)
    # 질문 재료 qa_materials[] + 30초 카드·평가위원 시선·예비 장표 (형식 1.8, 구현기록 142~146, 결정기록 36). LLM 없음.
    # 숫자 대조·메시지·용어·규정 점검·슬라이드가 모두 정해진 뒤라 여기서 만든다. prev(앞 회차)가 있으면 이월(I6)
    report.update(QM.build(project, report, prev_report=(prev or {}).get("report"), msgs_in=msgs_in))
    # 다음 리허설 목표 정하기, 지난 회차 목표 판정
    report["goals"] = goals.make(report)
    report["goal_results"] = goals.evaluate((prev or {}).get("report", {}).get("goals"), report) if prev else []
    report["prev_id"] = (prev or {}).get("report", {}).get("id")
    # 메시지 품질 경고(규칙 코드, 점수 밖 "확인해 보세요", 핵심메시지 S9·구현기록 156). 발표 건이 없으면 None
    from . import msgquality
    report["message_quality"] = msgquality.for_messages(
        msgs_in, project.get("slides_text", ""), project.get("script_text", ""), project.get("slide_titles")) if project else None
    # 말버릇(점수에는 안 씀). 형태소 분석은 이때만 따로 띄운다 — 약 1초 (구현기록 74)
    timer.start("habits")
    report["habits"] = habits.find(words, timeline.get("script", ""), dur)
    timer.stop("habits")
    # 청중에게 어떻게 보일 수 있나(30초 구간, 점수에는 안 씀, 구현기록 78)
    report["impressions"] = impressions.make(report, rubric["motion_rules"]["smile_threshold"])
    # 톤앤매너 고도화: 기본 채점이 끝난 뒤 비교 지표만 더한다.
    from . import scenes
    try:
        report.update(scenes.build(report, rubric, frames, wav, levels, (prev or {}).get("report"), project, prosody))
    except Exception as exc:
        # 선택 지표의 실패는 격리하고 이미 완성된 기본 리포트를 보존한다.
        report["warnings"].append(f"톤앤매너 비교 지표를 계산하지 못했습니다 ({type(exc).__name__}).")
    # 사전 코칭에서 고른 행동(W-E8, 작업문서 C9) — 회차 스냅샷 timeline.coaching_plans를 메시지 구간에 붙임. 실패해도 기본 리포트는 지킴
    from . import plans
    try:
        plans.attach(report, timeline)
    except Exception as exc:
        report["coaching_outcomes"] = []
        report["warnings"].append(f"고른 행동의 관측을 붙이지 못했습니다 ({type(exc).__name__}).")
    if not (srt or reuse_words) and stt_double_check.enabled():
        timer.start("stt_double_check")
        try:
            report["words"] = stt_double_check.annotate(wav, words, term_list, project, warnings)
        except Exception as exc:
            warnings.append(f"숫자·용어 재전사 확인을 완료하지 못했습니다 ({type(exc).__name__}).")
        finally:
            timer.stop("stt_double_check")
    report["timing"] = timer.result()
    return report


def metric_view(metrics, rubric):
    """지표 값을 화면용으로 바꾼다: {지표: {"value", "label": 이름, "text": 단위 붙인 글(예: 336음절/분)}}."""
    return {k: {"value": v, "label": rubric["metrics"][k]["label"], "text": scoring.fmt(rubric, k, v)}
            for k, v in metrics.items()}


def judge_all(sents, msgs_in, rubric, dur, title, term_list, warnings, log=print, words=None):
    """코칭 전 LLM 판정 세 단계(메시지 전달·구성 체크·용어 점검)를 한다. 반환 (messages, structure, terms), 실패한 단계는 None.

    왜 함수로 뺐나: 측정 도구(tools/measure_llm.py)가 분석과 똑같은 판정을 묶는 방식만 바꿔 재려고 (구현기록 82).
    순서: LLM_PARALLEL이 off·votes면 예전처럼 메시지 → 구성 → 용어 차례로. stages·all이면 세 단계를 동시에
          (단계끼리 서로의 결과를 쓰지 않음. 코칭은 셋의 결과와 점수를 쓰므로 이 함수가 끝난 뒤에 묻는다)
    예전에는 용어 점검이 점수 계산 뒤에 있었으나 점수와 상관없어 여기로 옮겼다(결과 같음, 단계 표시 순서만 바뀜)
    warnings는 여러 스레드가 함께 덧붙인다(list.append는 한 번에 하나씩 들어가 안전, 순서만 섞일 수 있음)
    """
    def _messages():
        if not msgs_in:
            return None
        log(f"꼭 전달할 메시지 확인 중 ({llm.LLM_MODEL}, {llm.VOTES}회 다수결)")
        try:
            return llm.judge_messages(sents, msgs_in, title, warn=warnings)
        except Exception as e:
            warnings.append(f"메시지 전달 확인 실패: {e}")
            return None

    def _structure():
        return judge_structure(sents, rubric, dur, title, warnings, log, words=words)

    def _terms():
        if not term_list:
            return None
        log("용어 점검 중")
        try:
            # words: 다른 이름 단어의 확신값으로 "판정 불가" 상태를 정할 때 (구현기록 131). 측정 도구는 안 넘겨도 됨(상태만 덜 채워짐)
            return crosscheck.check_terms(sents, term_list, warn=warnings, words=words)
        except Exception as e:
            warnings.append(f"용어 점검 실패: {e}")
            return None

    if llm.PARALLEL in ("stages", "all"):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as ex:
            fs = [ex.submit(f) for f in (_messages, _structure, _terms)]
            return tuple(f.result() for f in fs)
    return _messages(), _structure(), _terms()


def judge_structure(sents, rubric, dur, title, warnings, log=print, cached=None, words=None):
    """구성·메시지 체크. 실패하면 None이고 그 항목은 측정 불가로 남는다.
    cached: 이미 판단한 LLM 체크 {id: 결과}. 상황을 바꿔 다시 채점할 때 새로 생긴 체크만 LLM에 묻는다.

    입력: sents 문장, rubric 기준표(items.structure.checks), dur 길이, title 제목, warnings 경고 리스트, log
    출력: {"checks": [체크별 결과 {id, label, pass, quote, rejected …}], "rate": 통과 비율} 또는 None
    방법: method가 "rule"인 체크(차례·전환 표지 S3·S4)는 코드가 문장 앞머리 단어로, 나머지(S1·S2·S5 등)는 LLM이
          예/아니오 + 인용으로 답하고 코드가 인용 위치를 확인한다 (결정기록 4)
    기준값: 문장이 3개 미만이면 판단하지 않는다. 근거 기록 없음
    구성 점수는 아직 시험 중이라 종합에서 뺀다 (결정기록 4)
    """
    item = rubric["items"].get("structure")
    if not item:
        return None
    if len(sents) < 3:
        warnings.append("구성·메시지: 문장이 3개 미만이라 판단하지 않음")
        return None
    cached = cached or {}
    checks = item.get("checks") or []
    if not checks:  # 체크가 하나도 없으면 비율을 낼 수 없다(예전엔 0으로 나누기, 구현기록 45)
        return None
    rule = {c["id"]: llm._marker_check(c, sents) for c in checks if c.get("method") == "rule"}
    # method "hold": 이 녹화로는 확인할 근거가 없는 체크(W-E7 P2 — 혼자 찍은 연습엔 청중 반응이 없음). LLM에 묻지 않고 늘 보류(pass None)
    rule |= {c["id"]: hold_check(c) for c in checks if c.get("method") == "hold"}
    ask = [c for c in checks if c.get("method") not in ("rule", "hold") and c["id"] not in cached]
    got = {}
    if ask:
        log(f"구성·메시지 확인 중 ({llm.LLM_MODEL}, {llm.VOTES}회 다수결)")
        try:
            got = {c["id"]: c for c in llm.judge_structure(sents, ask, dur, title, warn=warnings)["checks"]}
        except Exception as e:
            warnings.append(f"구성·메시지 확인 실패, 측정 불가로 둠: {e}")
            return None
    res = [dict(rule.get(c["id"]) or got.get(c["id"]) or cached[c["id"]]) for c in checks]
    for check, row in zip(checks, res):
        if check["id"] in cached and row["pass"] is True and llm.disallowed_structure_quote(check, row.get("quote")):
            row["pass"] = False
            row.update(rejected=check["quote_disallow_why"], unstable=False)
            if "votes" in row:
                row["votes"] = [False] * len(row["votes"])
    llm.apply_prerequisites(checks, res)
    for c, r in zip(checks, res):
        if c.get("wait_after"):  # P1: 질문 끝 → 발표자의 다음 말까지 초(C5 wait_after_sec)
            r["wait_after_sec"] = wait_after(r.get("quote"), r.get("t"), words) if r.get("pass") else None
    rate = pass_rate(res)
    return {"checks": res, "rate": rate} if rate is not None else None


def hold_check(c):
    """확인할 근거가 없는 체크의 결과 — 판단 보류(pass None). 통과 비율 분모에서 빠진다(pass_rate)."""
    return {"id": c["id"], "label": c["label"], "method": "hold", "pass": None, "quote": "", "t": None,
            "rejected": "", "reason": c.get("hold_reason", "판단 보류")}


def pass_rate(checks):
    """구성 체크 통과 비율. 판단 보류(pass None)는 분모에서 뺀다(W-E7 F16: 미측정 항목은 분모 제외). 셀 체크가 없으면 None."""
    judged = [x for x in checks if x["pass"] is not None]
    return sum(bool(x["pass"]) for x in judged) / len(judged) if judged else None


def wait_after(quote, t, words):
    """질문 인용의 마지막 단어 끝부터 다음 단어 시작까지 초(소수 1자리). W-E7 P1, 작업문서 C5.

    #329 지원 님 리뷰: 예전엔 받아 적기 문장 끝부터 다음 문장까지 쟀다. "경험이 있으신가요? 저는 있습니다."가 한 문장이면
    스스로 답을 마친 뒤의 간격이 '질문 뒤 기다린 시간'으로 보였다. 이제 인용 끝과 다음 단어가 단어 시각으로 정렬될 때만 잰다.
    방법: 인용 문장 시작(t)부터 단어를 이어 붙여(llm.norm) 인용 전체가 처음 들어오는 단어 = 인용 끝 단어.
          인용이 단어 중간에서 끝나거나, 못 찾거나, 끝 단어가 마지막 단어(영상 끝)거나, 다음 단어와 겹치면 None(보류).
    바로 이어 말했으면 0.0도 그대로 남긴다. 기다린 시간을 참여 효과로 바꾸지 않는다(F16) — 관측값만.
    """
    q = llm.norm(quote or "")
    if t is None or not q or not words:
        return None
    i0 = next((i for i, w in enumerate(words) if w["start"] >= t - 0.05), None)
    if i0 is None:
        return None
    acc = ""
    for k in range(i0, min(len(words), i0 + 120)):  # 인용은 한두 문장 — 120단어 안에서 찾음
        acc += llm.norm(words[k]["word"])
        if q in acc:
            if not acc.endswith(q) or k + 1 >= len(words):
                return None  # 인용이 단어 중간에서 끝남 / 인용 끝이 마지막 단어(영상 끝)
            gap = words[k + 1]["start"] - words[k]["end"]
            return round(gap, 1) if gap >= 0 else None
    return None


def merge_messages(structure, messages, rubric, warnings):
    """꼭 전달할 메시지가 있어 S1을 뺐으면, 그 자리에 메시지 전달 비율을 넣어 구성 통과 비율을 다시 낸다 (기준표 1.1, 구현기록 216).

    왜: rubric_for는 "S1은 메시지별 전달 확인으로 대신함"이라며 S1을 빼는데, 실제로는 전달 결과를 넣지 않아 분모만 5 → 4로 줄었다.
        메시지 3개를 하나도 말하지 않은 4회차가 S1 미통과였던 3회차보다 구성 점수가 올랐다(12/3 승민 님 3·4회차 질문).
    방법: S1 자리 체크 하나 = 전달한 메시지 수 ÷ 메시지 수(0~1, '부분'은 전달 아님). 통과 비율 = (다른 체크 통과 수 + 이 값) ÷ 체크 수.
          pass는 모두 전달했을 때만 true. 메시지 판정이 실패했으면(None) 구성 점수를 내지 않는다 — 빼고 내면 다시 분모만 줄어든다
    입력: structure judge_structure 결과(None이면 그대로), messages llm.judge_messages 결과, rubric 기준표, warnings 경고 목록
    출력: 고친 structure(사본) 또는 None
    """
    if not structure or not (rubric.get("items", {}).get("structure") or {}).get("note_messages"):
        return structure
    if not messages or not messages.get("total"):
        warnings.append("구성·메시지: 꼭 전달할 메시지 판정이 없어 구성 점수를 내지 않음(S1 자리를 채울 수 없음)")
        return None
    got, n = int(messages.get("delivered") or 0), int(messages["total"])
    s1 = {"id": "S1", "label": "꼭 전달할 메시지 전달", "method": "messages", "pass": got == n, "share": round(got / n, 3),
          "delivered": got, "total": n, "quote": "", "rejected": ""}
    checks = [s1] + [c for c in structure["checks"] if c["id"] != "S1"]  # 기준표 순서대로 S1이 맨 앞
    judged = [c for c in checks if c["id"] == "S1" or c["pass"] is not None]  # 판단 보류(P2 등)는 분모에서 뺌(W-E7)
    rate = (sum(1 for c in judged if c["id"] != "S1" and c["pass"]) + s1["share"]) / len(judged)
    return {**structure, "checks": checks, "rate": rate}


def attach_structure(items, structure):
    """체크 결과를 항목 근거에 붙인다 (리포트·LLM 코칭이 함께 본다).

    입력: items 항목 점수(structure 항목을 고침), structure judge_structure 결과
    출력: 없음 — items["structure"]에 checks와 근거 문장(통과/미통과/인정 안 함 + 인용)을 더한다
    """
    it = items.get("structure")
    if not it or not structure:
        return
    it["checks"] = structure["checks"]
    for c in structure["checks"]:
        if c.get("method") == "messages":  # S1 자리 = 메시지 전달 비율(merge_messages)
            it["evidence"].append(f"{c['id']} {c['label']}: {c['delivered']}/{c['total']}")
            continue
        if c["pass"] is None:  # 판단 보류(W-E7 P2) — 감점 아님
            it["evidence"].append(f"{c['id']} {c['label']}: 판단 보류 — {c.get('reason', '')}")
            continue
        mark = "통과" if c["pass"] else ("인정 안 함: " + c["rejected"] if c["rejected"] else "미통과")
        it["evidence"].append(f"{c['id']} {c['label']}: {mark}" + (f" — \"{c['quote']}\"" if c["pass"] else ""))


def rescore(report: dict, timeline: dict, log=print, project=None):
    """대본·상황·다시 하기 구간 처리만 바꿔 다시 채점한다. 저장된 측정값에 현재 기준표를 적용한다.
    구성 체크는 새로 생긴 LLM 체크만 묻는다 (없으면 몇 초, 있으면 20초 안팎).

    입력: report 이미 만든 리포트, timeline 바뀐 대본·상황·exclude_restarts, project 발표 건
    출력: 같은 report를 고쳐서 돌려준다 (items·total·script·metrics·findings·restarts·goals 다시 계산)
    쓰는 곳: 리포트 화면에서 상황(결정 요청·사과)을 바꾸거나, '잠깐, 다시' 빼기를 켜고 끌 때 (결정기록 5·8)
    주의: 몸 지표·말 지표는 다시 계산하지 않는다(저장된 metrics_raw를 씀). 모션만 다시 계산하려면 tools/remotion.py (구현기록 27)
    """
    # ── 1) 바뀐 상황으로 기준표, 바뀐 대본으로 태그 지표만 새로
    context = [c for c in scoring.CONTEXTS if c in (timeline.get("context") or [])]
    rubric = rubric_for(context, project)
    # 녹화 중 받아 적기를 썼나(버전 조건 live). 1.1 이전 리포트는 models.stt 문구로 알아본다
    live_used = bool((report.get("score_conditions") or {}).get("live") or "녹화 중" in str((report.get("models") or {}).get("stt", "")))
    # analyze와 같은 입력으로(구현기록 218): 대본이 비면 발표 건 스크립트, 형식이 잘못된 프레임은 뺌.
    # 예전엔 timeline 대본만 봐서 발표 건 스크립트로 분석한 회차를 다시 채점하면 대본 태그 지표(톤앤매너)가 측정 불가가 됐다
    timeline = with_project_script(timeline, project)
    timeline = timeline_schema.normalize(timeline, report["duration"], stored=True)
    script, events, sm = S.analyze_script(timeline.get("script", ""), report["words"], timeline.get("frames") or [],
                                          report["duration"])
    raw = dict(report.get("metrics_raw") or {k: v["value"] for k, v in report["metrics"].items()})
    raw.update(sm)
    # ── 2) 구성 체크: 이미 물어본 LLM 체크는 그대로 쓰고 새로 생긴 것만 묻는다
    warnings = [w for w in report.get("warnings", []) if not w.startswith("구성·메시지")]
    if timeline.get(timeline_schema.ADJUSTED) and timeline_schema.WARNING not in warnings:
        warnings.append(timeline_schema.WARNING)
    old_checks = {c["id"]: c for c in report["items"].get("structure", {}).get("checks", []) if c.get("method") == "llm"}
    structure = None
    if old_checks or report["models"].get("llm"):  # 처음에 LLM 없이 분석한 리포트는 그대로 측정 불가
        structure = judge_structure(report["transcript"], rubric, report["duration"], report["title"], warnings, log, old_checks,
                                    words=report.get("words"))
    structure = merge_messages(structure, report.get("messages"), rubric, warnings)  # 구현기록 216
    raw.pop("structure_rate", None)
    if structure:
        raw["structure_rate"] = structure["rate"]
    # ── 3) '다시' 구간 처리 → 점수 다시 계산, 유효한 코멘트는 옮겨 붙인다
    rs = (report.get("restarts") or {}).get("list", restarts.detect(report["transcript"]))
    # '다시' 구간 빼기는 기본 끔(기준표 1.1, 구현기록 216): 켜 두면 "다시 하겠습니다"라고 말할 때마다 그 앞 실수가 점수에서 빠져 후해진다.
    # 사람 채점(12/1)에서 더듬기·되풀이 3곳을 사람은 감점했다. 앱은 이 값을 안 보내므로 엔진 기본값이 곧 동작. 엔진 화면 스위치로 켤 수 있다
    exclude = timeline.get("exclude_restarts", False)
    findings_raw = scoring.review_saved_face_touches(report.get("findings_raw", report["findings"]))
    talk_dur = report["duration"] - ((report.get("pre_talk") or {}).get("end") or 0.0)
    metrics, findings, removed = apply_restarts(raw, report["events"], findings_raw, rs,
                                                talk_seconds(report["events"], talk_dur), exclude, rubric)
    items = scoring.score_items(metrics, rubric)
    attach_structure(items, structure)
    same_context = context == report.get("context", [])
    for k, it in items.items():
        old = report["items"].get(k, {})
        if old.get("score") != it["score"] or (k == "structure" and not same_context):
            continue  # 이전 점수·체크를 설명하는 문장을 새 측정 근거로 보여 주지 않는다.
        for f in ("comment", "tip", "comment_unverified", "tip_unverified",
                  "comment_offtopic", "tip_offtopic"):
            if f in old:
                it[f] = old[f]  # 구성 코멘트는 상황이 바뀌면 판정과 어긋나므로 버린다
    # 총점 보류된 회차는 다시 채점해도 보류 그대로(발표 말소리는 바뀌지 않음, 구현기록 204)
    total = None if report.get("score_hold") else scoring.total(items, rubric)
    report.update(items=items, script=script, total=total,
                  total_items=scoring.total_items(items, rubric), context=context,
                  total_100=scoring.total_100(total), total_basis=scoring.total_basis(items, rubric),  # 형식 1.4 (구현기록 100)
                  rubric_version=score_version(rubric, live_used, exclude),
                  score_conditions=score_conditions(rubric, live_used, exclude),
                  warnings=warnings, metrics_raw=raw,
                  metrics=metric_view(metrics, rubric), findings=findings, findings_raw=findings_raw,
                  restarts={"list": rs, "excluded": bool(exclude), "removed": removed})
    report["events"]["gesture_types"] = events
    scoring.attach_slides(report["findings"], report.get("slides"))
    scoring.attach_slides(report["findings_raw"], report.get("slides"))
    scoring.attach_quotes(report["findings"], report.get("transcript"))  # 다시 채점해도 quote 유지(예전 리포트엔 새로 생김)
    scoring.attach_quotes(report["findings_raw"], report.get("transcript"))
    for k, v in (("status", "DONE"), ("error", None), ("attemptId", None)):
        report.setdefault(k, v)
    # 형식 번호는 덮어쓴다: 다시 채점하면 아래에서 habits·impressions(형식 1.2 칸)가 붙는데, setdefault로 두면 옛 리포트가
    # "1.1"로 남아 칸과 번호가 어긋났다(1117 압축 때 9개 다시 채점에서 발견, 구현기록 80)
    report["schemaVersion"] = SCHEMA_VERSION
    scoring.add_score_100(report["items"])  # 다시 채점해 바뀐 최종 점수로 항목 100점 칸 (형식 1.4, 구현기록 100)
    # 형식 1.7 칸(규정 점검·질문 재료)은 대본·상황과 무관해 다시 계산하지 않는다. 다만 옛 리포트를 다시 채점하면 번호만 1.7이 되고
    # 칸이 없게 되므로(구현기록 80과 같은 어긋남) 없을 때만 채운다 — 규칙 코드라 LLM 없이 몇 ms. 앞 회차는 몰라 이월은 없음
    if "rule_checks" not in report:
        report["rule_checks"] = rules.check_all(project, report.get("transcript") or [], report["duration"], terms=report.get("terms"),
                                                start=((report.get("pre_talk") or {}).get("end") or 0.0))
    if "qa_materials" not in report:
        report.update(QM.build(project, report))
    report["goals"] = goals.make(report)
    # 대본이 바뀌었을 수 있으니 말버릇도 다시(대본에 없는 말인지가 달라짐, 구현기록 74)
    report["habits"] = habits.find(report["words"], timeline.get("script", ""), report["duration"])
    report["impressions"] = impressions.make(report, rubric["motion_rules"]["smile_threshold"])
    return report


if __name__ == "__main__":
    d = ROOT / sys.argv[1]
    title = sys.argv[2] if len(sys.argv) > 2 else d.name
    tl = json.loads((d / "timeline.json").read_text())
    rep = analyze(d / "audio.wav", tl, title, use_llm="--no-llm" not in sys.argv)
    (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(f"총점 {rep['total']}  " + "  ".join(f"{v['label']} {v['score']}" for v in rep["items"].values()))
    for k, v in rep["metrics"].items():
        print(f"  {v['label']}: {v['text']}")
    for f in rep["findings"]:
        print(f"  {f['start']:5.0f}~{f['end']:3.0f}s {f['type']:7s} {f['text']}")
    print("경고:", rep["warnings"], "숫자 확인:", rep["number_check"], "시간:", rep["timing"])
