"""Swagger(OpenAPI) 문서용 모델과 설명. **응답을 거르거나 바꾸지 않는다** — `responses=`로 문서에만 쓴다.

왜: FastAPI가 /docs(Swagger)를 자동으로 만들지만, 이 서버는 입력을 dict·form으로 받고 출력을 dict로 내서 문서에 칸이 안 보였다.
    Spring(임승민)이 리포트를 가져가 저장할 때 쓰는 API부터 칸·예시를 적었다 (구현기록 42).
칸 전체 설명: docs/report_json_형식_1.0.md, 인계 문서 부록 C. 서버를 켜고 http://localhost:8000/docs
"""
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

TAGS = [
    {"name": "분석", "description": "영상 올리기 → 진행 확인 → 리포트 받기. Spring이 쓰는 기본 흐름"},
    {"name": "리포트", "description": "리포트 목록·조회·영상·재채점·지우기"},
    {"name": "발표 건", "description": "발표 자료·스크립트·꼭 전달할 메시지·제한 시간 (회차들의 묶음)"},
    {"name": "기타", "description": "채점·검증·질의응답(꼬리 질문 시제품)·설정 등 화면용 API"},
]


class Open(BaseModel):
    """문서에 없는 칸도 그대로 온다(엔진이 결과를 전부 내보냄)."""
    model_config = ConfigDict(extra="allow")


class AnalyzeAccepted(BaseModel):
    id: str = Field(description="세션(회차) id. 접수 시각 + 무작위 4자리", examples=["20261106-094927-e877"])


class Job(BaseModel):
    status: Literal["running", "done", "error"] = Field(description="running 분석 중 / done 끝남(리포트 있음) / error 실패")
    step: str = Field(description="지금 단계 문장(예: '전사 중 (Whisper large-v3-turbo)'), 끝나면 '완료', 실패면 이유",
                      examples=["LLM 코칭 작성 중 (qwen3:8b)"])
    # 화면용 단계 코드 (구현기록 87, 팀 프론트 요청 11/20). step 문장은 바뀔 수 있어 화면은 이 칸을 쓴다
    stage: Optional[Literal["QUEUED", "TRANSCRIBING", "MEASURING", "REPORTING"]] = Field(
        None, description="running일 때 지금 단계: QUEUED 앞 분석 기다림 / TRANSCRIBING 영상 받기·받아쓰기 / "
                          "MEASURING 말·몸·대본 지표 / REPORTING AI 판정·점수·코칭. done·error면 null", examples=["MEASURING"])


class ReportRow(Open):
    id: str
    title: str
    created: str = Field(description="접수 시각 (ISO, 한국 시간 +09:00. 예: 2026-11-09T14:07:12+09:00)")
    duration: Optional[float] = Field(None, description="영상 길이(초)")
    total: Optional[float] = Field(None, description="종합 점수 1~5")
    total_100: Optional[int] = Field(None, description="종합 점수를 100점으로: (total − 1) ÷ 4 × 100, 정수. total이 null이면 null (형식 1.4)")
    project_id: Optional[str] = None
    messages: Optional[list[int]] = Field(None, description="[전달한 수, 전체 수]")
    goals: Optional[list[int]] = Field(None, description="지난 회차 목표 [달성 수, 전체 수]")
    items: Optional[dict[str, Optional[float]]] = Field(None, description="항목별 점수 {speech_rate, delivery, confidence, tone_manner, structure}. null = 판단 보류")
    running: Optional[bool] = Field(None, description="분석 중이면 true (이때는 id·status·step·stage만 옴, stage는 Job과 같은 코드)")
    status: Literal["DONE", "RUNNING", "FAILED"] = Field(description="모든 행에 있음: DONE 성공 / RUNNING 분석 중 / FAILED 실패(이때는 error가 옴)")
    attemptId: Optional[str] = Field(None, description="성공 행: POST /api/analyze에 넘긴 attempt_id 그대로")
    error: Optional[dict[str, str]] = None


class Finding(BaseModel):
    item: str = Field(description="항목 id (speech_rate, delivery, confidence, tone_manner)")
    type: Literal["improve", "good", "hold"] = Field(description="고칠 점 / 잘한 점 / 판단 보류")
    start: float = Field(description="영상 시작부터 초")
    end: float
    text: str = Field(description="보여 줄 문장", examples=["이 구간 말 속도 약 369음절/분 · 이번 발표 평균 277"])
    code: str = Field(description="종류: FAST_SPEECH, SLOW_SPEECH, QUIET_VOICE, TRAILING_DROP, FILLER, MID_PAUSE, "
                                  "GAZE_AWAY, FACE_TOUCH, BODY_SWAY, LONG_SILENCE, FACE_NOT_VISIBLE, GOOD_GESTURE, SLIDE_STARE(슬라이드 쪽을 오래 보며 말함), SLIDE_REF(슬라이드를 가리키고 청중으로 돌아옴, 잘한 점)", examples=["FAST_SPEECH"])
    value: Optional[float] = Field(None, description="그 구간에서 잰 값 (속도·초·dB·횟수)")
    baseline: Optional[float] = Field(None, description="비교 기준 (본인 평소 속도 등)")
    slide: Optional[int] = Field(None, description="구간이 시작한 장 번호. 영상 OCR에서 자료의 장을 식별할 수 없으면 null")
    tip: str = Field(description="고치는 방법 한 줄")
    direction: Optional[Literal["down", "up", "side"]] = Field(None, description="GAZE_AWAY만: 벗어난 방향")
    events: list[dict[str, Any]] = Field(default_factory=list, description=(
        "형식 1.1: 그 지적의 근거가 된 사건 하나하나의 정확한 시각(초). 순간은 {t}, 구간은 {start, end}. "
        "FILLER는 word, QUIET_VOICE·TRAILING_DROP은 value(dB), GAZE_AWAY는 dir. 말 속도는 10초 평균이라 []"),
        examples=[[{"t": 22.11, "word": "어"}, {"t": 23.15, "word": "음·어(소리)"}]])


class Report(Open):
    """report.json 전체. 여기 적은 것 말고도 칸이 더 있다(형식 1.1, 맨 위 칸 43개)."""
    schemaVersion: str = Field(description="report.json 모양의 버전", examples=["1.1"])
    status: Literal["DONE", "FAILED"]
    error: Optional[dict[str, str]] = Field(None, description="실패 시 {code, message}")
    attemptId: Optional[str] = Field(None, description="POST /api/analyze에 넘긴 attempt_id 그대로")
    id: str
    title: str
    created: str
    duration: Optional[float] = None
    project_id: Optional[str] = None
    prev_id: Optional[str] = Field(None, description="같은 발표 건의 앞 회차 리포트 id")
    rubric_version: Optional[str] = None
    total: Optional[float] = None
    total_100: Optional[int] = Field(None, description="종합 점수를 100점으로: (total − 1) ÷ 4 × 100, 정수 (형식 1.4)")
    total_basis: Optional[dict[str, int]] = Field(None, description="총점을 낸 항목 수 {used, of}. 예: 감지 없이 올리면 {used: 2, of: 4} (형식 1.4)")
    items: Optional[dict[str, Any]] = Field(None, description="항목별 {label, score, score_100, rule_score, llm_adjust, comment, tip, focus, parts[] …}. score_100 = (score − 1) ÷ 4 × 100 정수, 측정 불가면 null (형식 1.4)")
    findings: Optional[list[Finding]] = None
    messages: Optional[dict[str, Any]] = Field(None, description="{delivered, total, checks[]{id, text, pass, quote, t, overlap …}}")
    slides: Optional[list[dict[str, Any]]] = Field(None, description="슬라이드별 {n, visit(영상 구간 순번), slide_id(재방문을 묶은 화면 번호), page(자료에서 식별한 장 번호, 불확실하면 null), title, start, end, dur, messages, improve, spoken, skipped, source, word_count(어절), syllable_count, speech_sec, spm(음절/분)}")
    slide_totals: Optional[list[dict[str, Any]]] = Field(None, description="영상의 고유 화면별 합계 {slide_id, page, visits, dur, word_count, syllable_count, speech_sec, spm}. spm은 총 발화 시간 기준.")
    slide_number_checks: Optional[dict[str, Any]] = Field(None, description="[J1] SLIDE_NUMBER_CHECK=1일 때 화면·등록 장표·제안서의 같은 수치를 발화와 대조 {compared, findings[]{slide, t, speech, screen_ref, slide_ref, proposal_ref}}. OCR 근거가 있으면 screen_ref에 원문·프레임 시각·확신값. 실제 장 번호·시각 또는 자료가 없으면 null.")
    timing: Optional[dict[str, float]] = Field(None, description="엔진 analyze 단계별 소요 시간(초, 소수 한 자리): stt 받아 적기(소리 읽기 포함), audio 말 지표, motion 몸 지표, script 대본 판정, judge AI 판정(메시지·구성·용어, LLM을 쓸 때만), llm AI 코칭(LLM을 쓸 때만), slide_video 화면 전환 감지(OCR 시간 초과와 실패도 포함), habits 말버릇, total 엔진 analyze 전체(위 단계 + 점수·리포트 조립·청중 인상, 영상 받기·작업 대기·브라우저 감지는 빠짐)")
    goals: Optional[list[dict[str, Any]]] = Field(None, description="다음 회차 목표")
    goal_results: Optional[list[dict[str, Any]]] = Field(None, description="지난 회차 목표 판정 {goal, status, now}")
    # 형식 1.8 (구현기록 140~147, 결정기록 35·36). 모두 점수(total·items)와 무관, LLM 없이 규칙 코드로 만든다
    rule_checks: Optional[dict[str, Any]] = Field(None, description="규정 점검 {in_score: false, flagged, skipped, checks[]{id RC1~RC6, label, "
                                                  "status 확인해 보세요/걸린 곳 없음/확인 안 함, message, items[]{where slide/speech, slide, t, quote, why, flag}}}. "
                                                  "발표 건이 없으면 null (형식 1.8)")
    questions: list[dict[str, Any]] = Field(default=[], description="리포트 예상 질문 {perspective, stance, q, direction, basis(LLM이 쓴 글)} + 형식 1.8: material_id(가장 가까운 질문 재료 id 또는 null), evidence_refs(그 재료의 원문 확인된 근거), basis_status 질문 재료 근거/근거 확인 안 됨")
    prosody: Optional[dict[str, Any]] = Field(None, description="비교용 운율·유창성(점수 밖, v0.9 점수와 무관) {pitch_range_st(화자 맞춤 범위로 옥타브 오류를 거른 높낮이 10–90 백분위 폭, 반음), pitch_range_raw_st(거르기 전), pitch_octave_suspect_ratio, pauses{threshold_sec 0.25, count, within(절 안쪽), between(. ? ! , 뒤 경계), per_min, within_per_min, median_sec, long_count(2초 이상), count_100ms}, articulation{rate, unit 음절/초, syllables, span_sec, excluded_pause_sec, phonation_sec, pause_min_sec}, loudness_variation{sd_db, range_db, steps, step_sec 0.1}}. 말이 없으면 각 값 null")
    qa_materials: list[dict[str, Any]] = Field(default=[], description="질문 재료 한 행씩 {id, rank, type, question(씨앗), question_type, requirement_refs[], "
                                              "evidence_refs[](원문 일치 확인된 것만), speech_ref, said_at, status 새로 나옴/이월, answer_status, practice, "
                                              "priority{score, weight, points, points_factor}, carried_from, persona, attitude, estimated} (형식 1.8)")
    qa_materials_info: Optional[dict[str, Any]] = Field(None, description="{count, by_type, dropped_no_evidence, weights, carried, resolved[], resolve_rate, top5_stability} (형식 1.8)")
    qa_cards: list[dict[str, Any]] = Field(default=[], description="RFP 숫자 조건마다 30초 카드 {id, value, rfp_quote, proposal, margin, speech, answer_30s} (I7, 형식 1.8)")
    evaluator_view: list[dict[str, Any]] = Field(default=[], description="평가항목 순서 두 줄 {requirement, memo{quote, t}, ask[], lines[]} — 등급·점수 없음 (QA1, 형식 1.8)")
    backup_slides: list[dict[str, Any]] = Field(default=[], description="예비 장표 추천 {after_slide, title, count, materials[], evidence[]} (QA5, 형식 1.8)")
    coverage: Optional[dict[str, Any]] = Field(None, description="배점 커버리지 {score_table{items[], sum_doc, trust, weights}, rows[]{id, req_id, eval_name, points_doc, points_pres, cells{proposal, slides, script, speech}{status 충족/부분/누락, quote, t, prob, method}}, items[], weighted, alerts[], time, messages, boundaries[], arithmetic[], map(배점 지도 — POST /api/projects/{pid}/coverage와 같은 모양 + 발화 칸)}. 발표 건이 없으면 null (형식 1.8)")
    registry: Optional[dict[str, Any]] = Field(None, description="4축 사실 레지스트리 {facts[](RFP·제안서·슬라이드·발화), messages[]{id, evidence_status confirmed/asserted/missing, numbers}}. 발표 건이 없으면 null (형식 1.8)")
    message_quality: Optional[dict[str, Any]] = Field(None, description="메시지 품질 경고 {messages[]{id, text, warnings[]{code, text}}} — 점수 밖 '확인해 보세요'. 발표 건이 없으면 null (형식 1.8)")


class DocQaMaterials(Open):
    """GET /api/projects/{pid}/qa_materials — 발표 전 문서끼리 질문 재료 (구현기록 184)."""
    stage: str = Field("documents", description="항상 documents(발표 전). 리포트의 qa_materials와 구분하려고")
    qa_materials: list[dict[str, Any]] = Field(default=[], description="리포트 qa_materials와 같은 행 모양. type은 요건 경계·RFP와 다른 제안·산술·위험한 곳만, "
                                              "speech_ref·said_at은 null. key가 리포트와 같은 규칙이라 리포트가 오면 key로 합침")
    qa_materials_info: Optional[dict[str, Any]] = Field(None, description="리포트와 같은 모양 + stage. 재료가 없으면 null")
    qa_cards: list[dict[str, Any]] = Field(default=[], description="RFP 숫자 조건 30초 카드(리포트와 같음), speech는 null")

class CoverageMap(Open):
    """POST /api/projects/{pid}/coverage — 리허설 전 배점 지도 (구현기록 196). 리포트 coverage.map과 같은 모양."""
    trust: bool = Field(description="배점표를 믿고 배점으로 가중했나. False면 points·points_share는 null(가중 없음으로 표시)")
    basis: Optional[str] = Field(None, description="무게 근거: 발표 배점 / 서류 배점(발표 배점 열 없음) / 같은 무게(배점표를 확실히 읽지 못함)")
    time_basis: Optional[str] = Field(None, description="시간 비율 근거: 스크립트 예상(리허설 전) / 발화(슬라이드 시간표) / 발화(문장 어림) / null")
    items: list[dict[str, Any]] = Field(default=[], description="평가 항목마다 {id, name, kind 정성/정량/null, points, points_share, "
                                        "cells{proposal, slides, script, speech}: {status 충족/부분/누락, cover 0~1, ref{row, req_id, quote, line, page, slide, t}} "
                                        "또는 null(그 자료 없음), expected_sec(스크립트 공백 뺀 글자 ÷ 5 올림), spoken_sec, time_share, "
                                        "time_flag(배점에 비해 짧게/길게), text(화면에 그대로 써도 되는 한 문장)}")
    evidence_points: Optional[dict[str, Any]] = Field(None, description="근거 있게 다룬 배점 {covered, partial, total, pct, basis 정성/가중 없음, display 화면 문장 — 가중 없음이면 % 대신 \"4개 중 충족 2·부분 2 (항목 기준·가중 없음)\"}. 리허설 전은 null")
    warnings: list[str] = Field(default=[], description="배점표 읽기 경고·가중 없음 안내·시간 비율 참고 안내")


class FailedReport(BaseModel):
    schemaVersion: str = "1.1"
    status: Literal["FAILED"] = "FAILED"
    error: dict[str, str] = Field(examples=[{"code": "RuntimeError", "message": "ffmpeg로 소리를 읽지 못함"}])
    attemptId: Optional[str] = None
    id: str
    title: str
    created: str
    project_id: Optional[str] = None


class SlidesUploaded(BaseModel):
    slides: int = Field(description="읽은 슬라이드 수 (숨긴 것 뺌)")
    titles: list[str]
    pages_without_text: list[int] = Field(description="본문 글자를 추출하지 못한 슬라이드 번호 (노트 제외)")
    hidden: int = Field(description="빼낸 숨긴 슬라이드 수")
    notes_slides: int = Field(description="발표자 노트가 있는 슬라이드 수")
    script_from_notes: bool = Field(description="노트로 스크립트를 채웠나")
    script_kept: bool = Field(description="노트가 있지만 이미 적은 스크립트를 그대로 뒀나")
    script_cleared: bool = Field(description="replace_script=true인데 새 파일에 노트가 없어 예전 스크립트를 비웠나")


class Project(Open):
    id: str
    title: str
    created: str
    updated: Optional[str] = None
    time_limit_min: Optional[float] = Field(None, description="제한 시간(분)")
    slides_text: Optional[str] = Field(None, description="'[슬라이드 N]\\n글자' 묶음")
    slide_titles: Optional[str] = Field(None, description="슬라이드 제목, 줄마다 하나")
    slides_reextract_required: bool = Field(description="저장된 장표가 현 추출기에서 아직 처리되지 않았음. 백엔드는 같은 버전의 원본이 있으면 조건부로 다시 전송")
    script_text: Optional[str] = Field(None, description="'[슬라이드 N]' 줄로 나눈 발표 스크립트")
    messages: list[dict[str, Any]] = Field(default=[], description="꼭 전달할 메시지 [{id: M1, text, source, why, quote, slide}]")
    terms: Optional[str] = Field(None, description="공식 용어, 쉼표로")
    rfp_text: Optional[str] = None
    proposal_text: Optional[str] = None
    bid_type: Optional[str] = None
    domain: Optional[str] = None
    # 규정 점검 입력칸 (형식 1.7, 구현기록 140). 화면은 프론트 몫, 엔진은 저장하고 report.rule_checks에서 씀
    presenter_name: Optional[str] = Field(None, description="발표자 이름 (RC1 PM 발표 대조)")
    presenter_role: Optional[str] = Field(None, description="발표자 역할, 예: PM·사업책임자·기술 총괄 (RC1)")
    pm_name: Optional[str] = Field(None, description="제안서에 적은 PM(사업책임자) 이름 (RC1)")
    company_names: list[str] = Field(default=[], description="회사 식별 낱말: 회사명·약칭·제품명·대표자명. 쉼표 글로 보내도 목록으로 저장 (RC3)")
    competitor_names: list[str] = Field(default=[], description="경쟁사 이름. 쉼표 글로 보내도 목록으로 저장 (RC4)")
    qa_time_limit_min: Optional[float] = Field(None, description="질의응답 시간(분). 발표 제한 time_limit_min과 나눠 넣음 (RC2)")
    score_items: Optional[str] = Field(None, description="사람이 넣는 배점표. 한 줄에 '평가 항목 | 서류 배점 | 발표 배점', 큰 항목은 '부모 > 항목', '계 | 80' 줄은 합계 검사용. RFP 표를 엔진이 확실히 못 읽을 때 이 배점으로 커버리지를 가중")


PROJECT_BODY_EXAMPLE = {"title": "전남 AI 오픈 플랫폼 제안", "time_limit_min": 4.5, "terms": "AI 오픈 플랫폼, MLOps",
                        "presenter_name": "김민준", "presenter_role": "PM", "pm_name": "김민준", "qa_time_limit_min": 5,
                        "company_names": ["큐랩", "QLab"], "competitor_names": ["경쟁사 A"],
                        "script_text": "[슬라이드 1]\n안녕하십니까 …\n\n[슬라이드 2]\n먼저 …"}

ANALYZE_FORM = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object",
    "properties": {
        "file": {"type": "string", "format": "binary", "description": "영상 파일 (mp4, mov, webm). file과 video_url 중 하나"},
        "video_url": {"type": "string", "description": "백엔드가 발급한 S3 presigned GET(https, 팀 버킷 MEDIA_BUCKET의 MEDIA_PREFIX 아래만). 있으면 분석 순서가 됐을 때 "
                                                        "임시 디스크(MEDIA_TMP_DIR)에 받아 분석하고, 성공·실패와 관계없이 지운다. 주소가 만료됐거나 403이면 "
                                                        "실패 리포트 error.code = MediaUrlExpired → 객체 키로 다시 발급해 새로 요청"},
        "title": {"type": "string", "description": "제목. 없으면 '제목 없음'"},
        "timeline": {"type": "string", "description": "브라우저 감지 결과 JSON 글자(64MB까지): {fps, frames[], script, context, project_id, "
                                                       "exclude_restarts, consent, fast_file}. 엔진 화면이 만들어 보냄 (인계 문서 부록 B)"},
        "attempt_id": {"type": "string", "description": "백엔드 연습 ID. 리포트의 attemptId로 그대로 돌아옴 (선택)"},
        "idempotency_key": {"type": "string", "description": "멱등 키(선택, 200자까지). 같은 키가 다시 오면 새 작업을 만들지 않고 처음 작업 id를 "
                            "돌려준다(처음 작업이 실패했어도). 엔진을 다시 켜도 기억함(세션 폴더). 없으면 매번 새 작업. "
                            "엔진은 글자 그대로 비교만 한다. 백엔드는 attempt-{회차}-video-{영상}-{번호}(11/30 20:01 승민) — 영상 주소 만료로 새로 접수할 땐 다른 키"},
        "research": {"type": "string", "format": "binary", "description": "연구 모드 원자료 gzip JSON(몸 33점 3D·손 21점·얼굴 계수 52개, 0.1초마다). "
                     "엔진 촬영 시험 화면만 보냄(선택, 백엔드는 안 보내도 됨). 세션 폴더에만 두고 리포트에 안 나옴, 영상과 같이 지움 (구현기록 75)"},
    }}}}}}
