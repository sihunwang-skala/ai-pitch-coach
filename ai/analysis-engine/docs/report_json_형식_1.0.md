# report.json 형식 1.0 → … → 1.6 → 1.7 → 1.8 (2026-11-08, 11/9·11/17·11/19·11/27·11/30·12/1 보완)

> **1.8 (11/30, #129) — 칸만 추가, 지운·바꾼 칸 없음, 모두 점수 밖(`total`·`items` 그대로).** 발표 건(project)이 없으면 `coverage`·`registry`·`rule_checks`·`message_quality`는 `null`, 질문 재료 칸은 빈 목록이다.
> | 칸 | 모양 | 뜻 |
> |---|---|---|
> | `coverage` | `{version, score_table, req_source, weights, rows[], items[], weighted{proposal, slides, script, speech}, alerts[], time, messages[], boundaries[], arithmetic[], method, model}` | 배점표·요구사항 추적 표. `score_table.items[]` = `{id, name, points, quote, …}`(RFP 배점), `rows[]` = 요구사항마다 제안서·슬라이드·스크립트·발화에 있는지, `weighted` = 배점 가중 커버리지(0~1, 예 `{"proposal": 0.974, "slides": 0.786, "script": 0.796, "speech": 0.688}`), `alerts[]` = "배점 큰데 발표에서 안 말함" 같은 알림, `boundaries[]` = RFP 한도(이상·이내)와 제안 값, `arithmetic[]` = 합계 계산 확인 |
> | `registry` | `{version, facts[], …}` | 4축(RFP·제안서·슬라이드·발화) 사실 목록과 메시지 근거 상태. 질문 재료가 읽는 중간 결과 |
> | `rule_checks` | `{in_score: false, checks[], flagged, skipped, note}` | 규정 점검 RC1~RC6(PM 발표·시간·회사 식별·경쟁사·제안서 밖 약속·공식 용어). `checks[]` = `{id, label, status, message, items[], …}`, `status`는 `"확인해 보세요"`(걸림)·`"걸린 곳 없음"`·`"확인 안 함"`(입력이 없어 점검 안 함). 예: RC2 시간 `{"limit_sec": 300, "duration": 253.6, "left_sec": 46.4, "left_ratio": 0.155}` |
> | `qa_materials[]` | `{id, rank, type, question, question_type, requirement_refs[], evidence_refs[{source, quote, role, how}], speech_ref{said, t, quote, text}, said_at, status, answer_status, practice, priority{score, weight, points}, persona, persona_name, key, …}` | 꼬리 질문 재료(LLM 없음). `type` = `"숫자 차이"`·`"제안서에 없는 약속"`·`"RFP와 다른 제안"`·`"빠뜨린 메시지"`·`"용어 바뀜"`·`"요건 경계"`·`"산술"`·`"위험한 곳"`. `key`로 회차 사이 같은 재료를 잇는다 |
> | `qa_materials_info` | `{count, by_type, weights, carried, resolved, prev_count, resolve_rate, …}` | 재료 개수·종류별 수, 지난 회차에서 이어진·풀린 수 |
> | `qa_cards[]` | `{id, value, unit, bound, rfp_quote, proposal{quote, value}, …}` | RFP 숫자 조건마다 30초 답변 카드 |
> | `evaluator_view[]`, `backup_slides[]` | 목록 | 평가위원 시선 질문, 예비 장표 후보 |
> | `message_quality` | `{messages[{id, text, warnings[]}], warned, title_flow, status}` | 메시지 문장 품질 경고(예: `two_claims` 한 문장에 주장 둘) |
> | `messages.checks[]` | `level`·`missing_numbers`·`partial` 추가 | 부분 전달(숫자 빠뜨림 등) |
>
> **1.7 (11/30, #126) — 숫자·용어 판정 상태 추가, 지운·이름 바뀐 칸 없음.** `crosscheck.mismatches[]`에 `status`·`base_kind`·`checks`·`prob`. `kind`에 새 값 3개(`"확인해 보세요"`·`"고쳐 말함 — 확인해 보세요"`·`"판정 불가 — 사람 확인"`). `terms.terms[]`·`variants[]`에 `status`(·`prob`). 백엔드는 `kind`를 글자 그대로 넘기고 `schemaVersion`은 `"1."`로 시작만 본다. 빨강은 `"틀림"`만.
>
> **1.8 뒤에 더한 칸 (12/1까지, 형식 번호 그대로, 모두 점수 밖)**
> | 칸 | PR | 모양·뜻 |
> |---|---|---|
> | `timing` | #121 | 단계별 초: `stt`·`llm`·`audio`·`motion`·`script`·`judge`·`coverage`·`habits`·`slide_video`·`stt_double_check` 중 돈 것 + `total`. 한 시계로 재고 한 번만 반올림 |
> | `eval_window`, `capture_check`, `clarity_comparison`, `scores_v1_candidate`, `baseline`, `scene_cards[]`, `emphasis[]`, `resolved_cards[]`, `points_clock[]` | #135 | 리허설 촬영 점검(`capture_check.items[] = {kind, ok, value, message}`, `badge`), 장면 카드(`{id, t0, t1, observation, next_action, basis, evidence_level, confidence_badge}`), 강조 장면, 후보 점수(비교용, 기존 `total`과 별개) |
> | `prosody` | #141 | 비교용 `{pitch_range_st, pitch_range_raw_st, pitch_octave_suspect_ratio, pauses{count, within, between, per_min, median_sec, long_count, …}, articulation{rate(음절/초), …}, loudness_variation{sd_db, range_db, …}}` |
> | `dropped_segments` | #142 | Whisper 필터가 버린 문장 `[{t0, t1, text, reason, prob}]`. 이번 분석에서 기록하지 않았으면(SRT·전사 재사용) `null`, 기록했는데 0건이면 `[]` |
> | `emphasis[].cues`·`cue_count`·`observed`, `deictic[]` | #147 | 강조 단서별 True/False/None(`loud`·`pause_after`·`pitch`·`gesture`), `"1/4"`, 관측 문장. `deictic[]` = "보시는 것처럼" 같은 말마다 가리키기·슬라이드 보기 관측 |
> | `findings` 새 code `SLIDE_STARE`·`SLIDE_REF`, `type` `"hold"` | #147 | 3절 표. 근거가 약하면(손끝이 닿은 걸 못 봄, 쉼이 전환·되말하기 후보 등) 고칠 점 대신 `type: "hold"`(확인) |
> | `words[].double_check` | #148 | `STT_DOUBLE_CHECK=1`일 때만. 숫자·용어를 다시 들어 다른 값이 뚜렷하면 그 어절에 `"확인해 보세요"`. 없으면 일치 또는 보류 |
> | `rule_checks.checks[].auto` | E3 | 발표 건에 `pm_name`·`company_names`가 비어 제안서에서 찾은 후보로 점검했으면 `{pm_name 또는 company_names: 값, quote: 찾은 원문}`, `message` 끝에 "(제안서에서 찾은 후보)". 사용자가 넣은 값이 있으면 없음. 화면은 "자동 후보" 표시용 |
> | `terms.auto` | E3 | 용어를 아무도 안 넣었으면 RFP에서 찾은 공식 용어 후보 `[{term, quote}]`(사업명 핵심·「」 시스템 이름, 법령 이름 뺌, 최대 3개). 이 후보로 용어 점검(RC6)이 돎 |
> | `messages.checks[].numbers_found` | 구현기록 197 | 디버그용 `{메시지 숫자 조각: {how, t, shared}}`. `how` = `"창 안"`(인용 앞뒤 3문장) 또는 `"발표 전체"`(창 밖 문장인데 메시지의 그 숫자 주변 낱말 `shared`를 공유, `t` = 그 문장 시각). 화면은 안 씀, `level`·`missing_numbers` 뜻은 그대로 |
> | `messages.checks[].confidence` | E2 (T2) | 확신 등급 `{level: "상"/"중"/"하", score: 0~1, reasons: [문장]}` — 다수결 표 갈림·코드가 LLM 답을 뒤집음·숫자를 발표 전체에서 찾음·다시 물음·낱말 겹침 낮음·부분 판정에서 깎음(`analysis/abstain.py`). 늘 붙음, 기존 `pass`·`level`·점수는 그대로 |
> | `messages.checks[].abstain`, `messages.abstained` | E2 (T2) | **`ABSTAIN=1`일 때만**: 확신 하인 칸에 `abstain: true`, 결과에 보류 수 `abstained`. 화면은 이 칸을 "판정 보류 — 직접 확인"으로 보이면 됨. 기본 꺼짐 |
> | `coverage.map` | 구현기록 196 | **배점 지도** — 리허설 전 API `POST /api/projects/{pid}/coverage`(영상 없이 자료만, LLM 없음, 저장 안 함) 응답과 **같은 모양**, 리포트에서는 발화 칸이 채워짐. 기존 `coverage` 칸(`rows`·`items`·`weighted` …)은 그대로. `{trust, basis, time_basis, items[], evidence_points, warnings[]}` |
> | `coverage.map.items[]` | 구현기록 196 | 평가 항목마다 `{id, name, kind("정성"/"정량"/null), points, points_share, cells{proposal, slides, script, speech}, expected_sec, spoken_sec, time_share, time_flag, text}`. `cells.*` = `{status: "충족"/"부분"/"누락", cover: 0~1, ref: {row, req_id, quote, line, page, slide, t} 또는 null(누락)}`, 그 자료가 없으면 칸 자체가 `null`. `expected_sec` = 항목에 이어진 스크립트 글자(공백 뺌) ÷ 5 올림(백엔드 스크립트 예상 시간과 같은 식, 스크립트 없으면 `null`). `spoken_sec`은 리포트에서만. `time_share` = 리허설 전 예상 시간끼리·리포트 발화 시간끼리 비율, `time_flag` = `"배점에 비해 짧게"`/`"배점에 비해 길게"`/null. `text` = 화면에 그대로 써도 되는 한 문장(예 `"개인정보 보호(15점) — 제안서·스크립트에 없음"`). `trust`가 false면 `points`·`points_share`·`time_flag`는 `null`(가중 없음) |
> | `coverage.map.evidence_points` | 구현기록 196 | 근거 있게 다룬 배점 `{covered, partial, total, pct(0~100), basis, display}` = (발화 칸 충족 항목 배점 + 부분 항목 배점 ½) ÷ 배점 합. `basis` `"정성"`(배점표를 믿고 유형을 읽음 — 정성 항목만 배점 가중) / `"가중 없음"`(유형이 없거나 배점표를 못 믿음 — 항목 수로). 리허설 전(발화 없음)은 `null`. `display` = 화면 문장: 정성이면 "정성 배점 40점 중 28점어치를 근거 있게 다룸 (70%)", 가중 없음이면 % 대신 "4개 중 충족 2·부분 2 (항목 기준·가중 없음)" |
> | `score_conditions`, `rubric_version` 뒤 조건, `items.structure.checks[]` S1 `method: "messages"` | 구현기록 216 | **점수에 영향(기준표 1.1).** `rubric_version`은 `"1.1"` 뒤에 비교 조건을 `+`로 붙인다: 상황(`+request`·`+apology`) → `+msg`(꼭 전달할 메시지 있음) → `+live`(녹화 중 받아 적기) → `+exclude-restarts`(재시작 구간 제외). 예 `"1.1+msg+live"`. 백엔드는 지금처럼 같은 문자끼리만 이으면 된다. `score_conditions` = `{rubric, context[], messages, live, exclude_restarts}`(같은 뜻을 칸으로). 메시지가 있으면 구성 체크 S1 자리 = `{id: "S1", label: "꼭 전달할 메시지 전달", method: "messages", pass(모두 전달), share(전달 수÷메시지 수), delivered, total}`, 통과 비율은 `share`를 0~1로 더함. `restarts.excluded` 기본값 `false`('다시' 구간을 빼지 않음) |
> | `metrics.pause_ratio`, 전달력 parts에 `pause_ratio` | 구현기록 222 | **점수에 영향(기준표 1.2).** 문장 중간 쉼 비율 0~1 = 문장 중간의 단어 사이에서 음성이 0.5초 이상 없는 시간의 합 ÷ 말한 구간. 문장 끝 뒤 쉼은 제외한다. 전달력 비중: 명료도 0.2·군말 0.25·말끝 0.2·작게 말함 0.15·쉼 비율 0.2. 소리 군말은 분당 횟수(`filler_per_min`)의 분모와 같은 구간(`events.speech_window`)에서 찾는다(기준 x5 3.0·x1 7.0). |


> **1.6 (11/30, #108):** 화면 전환 감지(`timeline.slide_video: true`)로 장을 나눈 리포트에 ① `slides[].slide_id`(같은 화면에 다시 돌아오면 같은 번호 — 되돌아간 구간을 묶는 열쇠) ② 맨 위 `slide_totals[]`(같은 `slide_id`끼리 합친 장별 합계)를 **추가**했다. 다른 칸은 그대로다.
> - `slide_totals[]` = `{"slide_id", "page", "visits": [그 화면을 본 visit 목록], "dur": 초 합, "word_count", "syllable_count", "speech_sec": 말한 초 합, "spm": 음절/분}`. `spm`은 합친 음절 ÷ 합친 말한 시간(구간별 spm의 평균이 아님), 말한 시간이 0이면 `null`. 감지로 나누지 않은 리포트는 `[]`
> - 장별 막대에서 "5장에 머문 시간"처럼 화면 하나로 보려면 `slide_totals`, 시간 순서(5 → 4 → 5)로 보려면 `slides`를 쓴다
> - 예(1장 → 5장 → 장 모름 → 5장, `slide_info`·`slide_totals`에 감지 결과를 넣어 뽑은 값):
>   `slides`: `{"n": 5, "source": "video", "visit": 2, "page": 5, "slide_id": 2, "title": "성과", "start": 10.0, "end": 20.0, "dur": 10.0, "word_count": 2, "syllable_count": 6, "speech_sec": 1.4, "spm": 257, …}`, 장을 모르는 구간은 `{"n": 3, "visit": 3, "page": null, "slide_id": 3, "title": "", …}`
>   `slide_totals`: `{"slide_id": 2, "page": 5, "visits": [2, 4], "dur": 15.0, "word_count": 3, "syllable_count": 8, "speech_sec": 1.8, "spm": 267}` — 두 번 본 5장의 spm은 두 구간 spm(257·300)의 평균이 아니라 합친 값
>
> **1.5 (11/30, #104):** `slides[]`에 ① 장별 말한 양·속도 ② 화면 전환 감지로 나눈 구간이면 출처·구간 번호·자료 장 번호를 **추가**했다.
> - 장별 말한 양·속도(시작 시각이 있는 모든 장): `word_count`(어절, 군말 포함), `syllable_count`(음절, 군말 제외), `speech_sec`(그 장에서 실제로 말한 초), `spm`(음절/분 = 60 × 음절 ÷ 말한 초, 말한 시간이 0이면 `null`). 장 경계에 걸친 어절은 시작한 장에 넣는다
> - 감지로 나눈 구간에만: `source: "video"`, `visit`(영상 안 구간 순번 1, 2, 3 …, 같은 화면에 돌아와도 새 번호), `page`(발표 자료에서 알아낸 장 번호, 확실하지 않으면 `null` — 그때 `title`은 `""`)
> - `n`: 감지 구간은 `page`가 있으면 `page`, 없으면 `visit`. 그 밖(넘긴 시각 기록·스크립트 추정)은 예전처럼 장 번호
> - 넘긴 시각 기록·스크립트 추정으로 나눈 리포트는 `source`·`visit`·`page`·`slide_id` 칸이 없다. 장별 말한 양·속도 칸은 있다
>
> **11/30 칸 추가(형식 번호 그대로 1.6):**
> - `timing`(#121): 엔진 analyze 단계별 소요 시간(초, 소수 한 자리) — `stt` 받아 적기(소리 읽기 포함), `audio` 말 지표, `motion` 몸 지표, `script` 대본 판정, `judge` AI 판정(메시지·구성·용어, LLM을 쓸 때만), `llm` AI 코칭(LLM을 쓸 때만), `slide_video` 화면 전환 감지(감지를 켰을 때만), `habits` 말버릇, `total` analyze 전체. 영상 받기·작업 대기·브라우저 감지는 `total`에 들어가지 않는다
> - 실패 리포트 `error.code`(#118): `VideoTooLong`(영상이 `MAX_VIDEO_MIN`분, 기본 20분을 넘음), `VideoLengthUnknown`(상한이 켜져 있는데 영상 길이를 확인하지 못함). 둘 다 다시 요청해도 같은 결과


> **칸 추가 (12/2, 형식 번호 그대로):** ① `score_hold` — 녹화 맨 앞 점검 대화를 뺀 뒤 발표 말소리가 30초보다 짧으면 `{"reason": "short_speech", "speech_sec", "min_sec": 30, "message": "평가할 발표 발화가 부족해요"}`, 아니면 null. 보류면 `total`·`total_100`은 null(항목 점수는 남음) — 화면은 종합 점수 자리에 `message`를 보이면 된다. ② `pre_talk` — `{"end": 발표 시작 초 또는 null, "sentences": [{start, end, text}]}` 녹화 맨 앞에서 뺀 점검 문장("마이크가 안 켜진 거 아니에요?"). 이 문장들은 `transcript`·`words`와 모든 지표에서 빠진다. 구현기록 204
> 기준표 버전은 `1.0.1`이다. 목소리 감지 기준도 발표 시작 이후에서 계산하며, 영상의 시간 좌표는 유지한다. 이전 `1.0` 점수와는 비교하지 않는다.

> **1.4 (11/27):** 맨 위에 ① `total_100`(총점을 100점으로: `(total − 1) ÷ 4 × 100`, 정수. total이 null이면 null. 예: 4.1 → 78, 5.0 → 100) ② `total_basis`(`{"used": 총점에 들어간 항목 수, "of": 총점에 넣을 수 있는 항목 수}`, 예: 감지 없이 올리면 `{"used": 2, "of": 4}`) ③ `items.{id}.score_100`(항목 점수도 같은 공식, 측정 불가면 null — 팀 Figma 리포트 탭 1 항목 카드·탭 3 회차 비교가 100점)을 **추가**했다. 엔진 점수·기준표·회차 비교는 1~5 그대로이고, 화면에 1~5와 100 중 무엇을 크게 보일지는 프론트가 고른다. 다른 칸은 그대로라 1.x를 읽던 코드는 그대로 동작한다. 1.3 이전에 저장된 리포트는 `GET /api/reports/{id}`가 `total_100`·`items.{id}.score_100`을 그 자리에서 채운다(`total_basis`는 없음). 결정기록 29, 구현기록 100

> **1.3 (11/19, 팀 요청 임승민):** ① 맨 위에 `total_items`(총점에 실제로 들어간 항목 id 목록, 기준표 순서)를 **추가**했다. 감지 결과(frames) 없이 올린 회차는 시선·안정감·톤앤매너가 측정 불가라 `["speech_rate", "delivery"]`처럼 짧아진다 → 회차 비교에서 이 목록이 같은 회차끼리만 총점을 잇는다. ② `items.{id}.focus`는 **항목 점수가 null이거나 가장 낮은 지표도 5점이면 null**이다(예전에는 측정 불가 항목에도 남은 지표가 focus로 나옴). focus는 이제 LLM이 꺼져 있거나 다시 채점해도 늘 계산된다(`scoring.pick_focus`). 다른 칸은 그대로라 1.x를 읽던 코드는 그대로 동작한다. 구현기록 86

> **1.1 (11/8 오후):** `findings[]`에 `events`(정확한 시각) 칸을 **추가**했다. 다른 칸은 그대로라 1.0을 읽던 코드는 그대로 동작한다. 아래 2절 끝 참고. `schemaVersion`은 `"1.1"`.

> **11/9:** 칸은 그대로(형식 1.1). 기존 칸 `rubric_version`이 `"0.5"` → `"0.6"`으로 올랐다. 기준값은 같지만 말 속도 음절 세기(영어·숫자 포함)와 AI 점수 조정 규칙이 바뀌어 점수가 달라졌기 때문이다. **점수 비교는 같은 `rubric_version`끼리** 한다. 앞으로도 점수가 달라지는 계산 변경이면 올린다(결정기록 21). `attemptId`는 단수(요청 form 칸은 `attempt_id`).

> **1.2 (11/17):** 맨 위에 `habits`(말버릇)·`impressions`(청중에게 어떻게 보일 수 있나) 칸을 **추가**했다. 다른 칸은 그대로라 1.x를 읽던 코드(백엔드 EngineReportHeader는 `"1."`이면 받음)는 그대로 동작한다. 리포트의 다른 칸과 같이 다루고(보는 사람 규칙도 같음), 점수에는 안 쓴다. 아래 1절 표 끝
>
> **11/16~17 오전(1.2 전):** 칸은 그대로(형식 1.1).
> - **시각 칸은 한국 시간 ISO 8601 + `"+09:00"`**(예 `"2026-11-16T14:07:12+09:00"`, PR #30): 리포트·목록·실패 리포트의 `created`, `media_deleted.at`. 예전에 시간대 없이 저장된 값도 돌려줄 때 바꾼다. Java는 `OffsetDateTime.parse`로 읽는다(`LocalDateTime.parse`는 오류). 구현기록 58
> - **`rubric_version` `"0.6"` → `"0.7"`**(11/17): 고개 숙임을 상반신 점으로 판정, 손이 손짓 높이에 있을 때만 손짓으로 셈 → 시선·톤앤매너 점수·지적이 바뀜(결정기록 26, 구현기록 63·64). 0.6 리포트와 바로 비교하지 않는다
> - **`rubric_version` `"0.7"` → `"0.8"`**(11/17): 얼굴 만지기 거리 0.8, 손짓 손목 0.7초 평활, BODY_SWAY·LONG_SILENCE 구간 지적 → 시선·안정감·톤앤매너 점수·지적이 바뀜(구현기록 65·66·69·76). 0.7은 develop #39, 0.8은 #40으로 머지(11/17). 0.6·0.7 리포트와 바로 비교하지 않는다
> - `models.stt_device`는 실제로 받아 적은 곳: `"cuda/float16 (GPU 서버)"`, `"cpu/int8"`, 섞이면 `" + "`로 이음, 다시 받아 적지 않았으면 `null`(PR #34, 구현기록 59)
> - `video_url`(S3 presigned GET)로 받은 회차는 분석 뒤 영상을 지우고 `media_deleted` = `{"at", "why"}`를 채운다. 주소가 만료되면 실패 리포트 `error.code`가 `"MediaUrlExpired"` → 새 주소로 다시 요청(PR #35, 구현기록 60)

팀 요청 「report_json_요청사항_1107」(임승민) 1~3절과 4절 3~9번을 반영한 형식이다. 기존 칸은 이름을 바꾸지 않고 **추가만** 했다.
필드 전체 설명은 「AI데이터_인계문서.pdf」 부록 C, 바뀐 코드는 `docs/구현기록.md` 35·46·48·49·58~60·66·69·74·77·78.

## 1. 맨 위에 추가한 칸

| 칸 | 값 | 비고 |
|---|---|---|
| `schemaVersion` | `"1.2"` (처음 `"1.0"`, 11/8 `"1.1"`) | report.json 모양의 버전. 칸을 더하거나 바꾸면 올린다 (`analysis/pipeline.py`의 `SCHEMA_VERSION`) |
| `status` | `"DONE"` / `"FAILED"` | |
| `error` | 성공 `null`, 실패 `{"code": "예외 이름", "message": "이유(500자까지)"}` | |
| `attemptId` | 백엔드 연습 ID 또는 `null` | `POST /api/analyze`에 form 칸 `attempt_id`로 넘기면 그대로 돌려준다 |
| `habits` (1.2) | `{openers, endings, phrases, repeats, script_used, method, rules}` | 말버릇(대본에 없는데 반복된 말). **점수에 안 씀.** `openers[]` 문장 시작 말(`word, count, script_count, share, times`), `endings` 말끝 `{yo, nida, other, hedge: {count, script_count, flag, times}}`("~것 같습니다"), `phrases[]` 자주 쓴 말(`text`는 형태소를 띄어 쓴 것 — 화면엔 띄어쓰기를 빼고, `count, script_count, per_min, times`), `repeats[]` 같은 말 두 번(`word, t`). `times`는 초(최대 5개). `method` `"morph"`(형태소) / `"words"`(형태소 분석 실패 때 낱말). 구현기록 74 |
| `impressions` (1.2) | `{windows, summary, rules, win}` | 30초 구간마다 행동으로 본 인상. **속마음 추정 아님, 점수에 안 씀.** `windows[]` = `{start, end, impressions: [{key, label, kind(caution/good), weak(근거 약함), cues: [{name, value, text}], basis(근거 연구)}]}`, `summary[]` = `{key, label, kind, count, share}`. key: unsure(자신 없어 보일 수 있어요)·flat(단조로워 보일 수 있어요)·tense(긴장해 보일 수 있어요, weak)·trust(믿음직해 보여요)·warm(따뜻해 보여요). flat은 상반신이 보인 구간만(동작 감지가 없으면 안 나옴, 구현기록 93). 구현기록 78 |

| `slide_number_checks` [J1] | `{compared, findings[]}` | `SLIDE_NUMBER_CHECK=1`일 때 포함. 영상 입력은 해당 장 OCR과 등록 장표·제안서 수치가 일치할 때 발화와 대조. 차이는 `{slide, t, speech, screen_ref, slide_ref, proposal_ref}`에 기록. 근거마다 `value, unit, frag, quote`, 화면 OCR에 `t`(프레임 초)·`confidence`, 제안서에 `line`(1부터). 기록된 장 넘김 이벤트를 쓰면 `screen_ref=null`. 행의 `t`는 숫자를 처음 말한 초. 자료·장·시각이 없으면 `null`, `compared=0`은 비교 보류. 첫 OCR에서 항목과 숫자를 확인하지 못하면 같은 장 안에서 재확인(영상당 8프레임 상한). 확인한 수치가 서로 다르면 보류. |

**실패한 분석** — 실패 리포트는 `report.json`이 아니라 `error.json`에 저장한다(목록·비교·도구가 report.json을 읽다 깨지지 않게).
API에서는 똑같이 받는다.
- `GET /api/reports/{id}` → `{"schemaVersion", "status": "FAILED", "error", "attemptId", "id", "title", "created", "project_id"}`
- `GET /api/reports` 목록 → 실패한 것은 `{"id", "title", "created", "project_id", "status": "FAILED", "error"}`
- `GET /api/jobs/{id}` → `{"status": "error", "step": "이유"}`
- 목록의 **모든 행에 `status`**가 있다: 성공 `"DONE"`(+ `attemptId`), 분석 중 `"RUNNING"`(`id`·`step`·`running`만), 실패 `"FAILED"`(11/8 팀 요청으로 추가).

## 2. findings(구간 지적)에 추가한 칸

```json
{
  "item": "speech_rate", "type": "improve", "start": 10.0, "end": 20.0,
  "text": "말이 빨라요 (약 397음절/분, 평소 302)",
  "code": "FAST_SPEECH", "value": 397, "baseline": 302, "slide": 3,
  "tip": "문장 끝마다 반 박자 쉬어 보세요"
}
```

- `findings`와 `findings_raw`("잠깐, 다시" 구간을 빼기 전) 둘 다 같은 모양이다.
- `slide`는 대본(`[슬라이드 N]`)으로 슬라이드 구간을 추정했을 때만 채운다. 없으면 `null`.
- 이웃한 10초 구간에서 같은 code가 이어지면 하나로 합친다. 합칠 때 `value`는 초·횟수면 **더하고**, 빠른 속도·dB·멈춤은 **가장 큰 값**, 느린 속도는 **가장 작은 값**.
- 한 구간에 문제가 둘이면 지적도 둘이다. 예전의 "머뭇거림: 멈춤 · 군말"은 `MID_PAUSE`와 `FILLER` 두 개로 나뉜다.

### 1.1에서 추가: `events` — 정확한 시각

구간 지적은 10초 창 단위(`start`·`end`)다. 그 안에서 **실제로 일어난 사건 하나하나의 시각**을 `events`에 넣는다(구현기록 46).

```json
{ "code": "FILLER", "start": 20.0, "end": 30.0, "value": 5,
  "events": [{"t": 22.11, "word": "어"}, {"t": 23.15, "word": "음·어(소리)"}, {"t": 24.09, "word": "음"}] }
{ "code": "GAZE_AWAY", "start": 20.0, "end": 30.0, "value": 4.8, "direction": "down",
  "events": [{"start": 19.6, "end": 23.3, "dir": "down"}, {"start": 24.9, "end": 26.0, "dir": "down"}] }
```

| code | events 한 개 |
|---|---|
| `FILLER` | `{t, word}` — word가 `"음·어(소리)"`면 소리로 찾은 군말 |
| `MID_PAUSE` | `{start, end}` 멈춘 구간 |
| `GAZE_AWAY` | `{start, end, dir}` 벗어난 구간(창 밖으로 걸쳐 있으면 잘라 내지 않음) |
| `FACE_NOT_VISIBLE` | `{start, end}` 얼굴이 안 보인 구간 |
| `QUIET_VOICE` | `{start, end, value}` 작게 말한 문장, 평소보다 작은 dB |
| `TRAILING_DROP` | `{t, value}` 말끝 시각, 감소 dB |
| `FACE_TOUCH` | `{start, end}` |
| `LONG_SILENCE` | `{start, end}` (문장 사이 침묵, events.long_silences에도 `after` 앞 단어와 함께) |
| `BODY_SWAY` | `{start, end, value}` (value = 5초 창 흔들림 최댓값, 어깨너비 배수) |
| `GOOD_GESTURE` | `{t}` 손짓 시각 |
| `SLIDE_STARE` | `{start, end, speech_sec}` 몸을 슬라이드 쪽으로 돌린 구간과 그 안에서 말한 초 (#147) |
| `SLIDE_REF` | `{start, end, point: [a, b], turn: [a, b]}` 가리킨 구간·몸 돌린 구간 (#147) |
| `FAST_SPEECH`·`SLOW_SPEECH` | `[]` — 10초 평균이라 순간 시각이 없음 |

기준표 0.8·형식 1.2 때 맨 위 `events`에 더한 칸(findings의 events와 따로):

| 칸 | 한 개 | 뜻 |
|---|---|---|
| `events.sways` | `{start, end, value}` | 몸이 흔들린 구간: 5초 창 어깨 중심 좌우 흔들림 ÷ 어깨너비가 0.08을 넘는 초가 6초 이상 이어진 곳. value = 그 구간 최댓값. 기준표에 `sway_segment_std`가 없으면(0.7 이전) 칸이 없음. BODY_SWAY의 재료 (구현기록 66) |
| `events.long_silences` | `{start, end, after}` | 문장 사이 3.5초 이상 침묵, after = 침묵 앞 단어. LONG_SILENCE의 재료 (구현기록 69) |
| `events.others_visible` | `{start, end}` | 다른 사람이 화면에 보인 구간(1초 이상). 브라우저가 people를 보낸 새 녹화만 칸이 생김. 지표는 발표자 것만, warnings에도 한 줄 (구현기록 77) |

- 시각은 영상 시작부터 초(소수 둘째 자리). 이웃한 창을 합치면 events도 이어 붙이고, 두 창에 걸친 같은 구간은 한 번만 넣는다.
- 같은 1.1에서 `metrics.filler_count`(·`metrics_raw.filler_count`)도 추가: **점수에 쓴 군말 총횟수**("잠깐, 다시" 구간을 빼면 `metrics`는 뺀 값, `metrics_raw`는 뺀 전). 점수는 분당 값 `filler_per_min`으로 내고 이 칸은 회차 비교용(팀 요청)
- 목록 `GET /api/reports`는 모든 행에 `status`(DONE/RUNNING/FAILED), 성공 행에 `attemptId`
- 화면 추천: 띠(10초)는 그대로 두고 그 안에 정확한 지점을 점·막대로, 누르면 그 순간부터 재생. 엔진 화면 `web/js/report.js`의 `evChips`, `charts.js`의 events 그리기 참고.

## 3. code 목록 (지금 나오는 것)

| code | type | item | 문장 | value | baseline |
|---|---|---|---|---|---|
| `FAST_SPEECH` | improve | speech_rate | 말이 빨라요 (약 N음절/분, 평소 N) | 음절/분 | 본인 평소 속도 (10초 구간 중앙값, 1분 미만 영상은 null) |
| `SLOW_SPEECH` | improve | speech_rate | 말이 느려요 (약 N음절/분, 평소 N) | 음절/분 | 본인 평소 속도 |
| `QUIET_VOICE` | improve | delivery | 목소리가 작아졌어요 (평소보다 NdB 작음) | 평소보다 작은 dB | null |
| `TRAILING_DROP` | improve | delivery | 말끝이 작아져요 (NdB 감소) | 감소 dB | null |
| `FILLER` | improve | **delivery** | 군말이 N번 나왔어요 (어, 음, 그러니까, 소리로 찾은 음·어 N) | 횟수 | null |
| `MID_PAUSE` | improve 또는 hold | confidence | 문장 중간에 N초 쉼이 있었어요 (+ " · 다음 부분으로 넘어가기 직전이에요(전환 후보)" / " · 앞의 말을 처음부터 다시 한 것일 수 있어요(되말하기 후보)" — 이때 hold) | 가장 긴 멈춤(초) | null |
| `GAZE_AWAY` | improve | confidence | 아래쪽을 N초 봤어요 (대본을 봤을 수 있어요) / 위쪽을 N초 봤어요 / 옆쪽을 N초 봤어요 | 벗어난 초 | null |
| `FACE_TOUCH` | improve 또는 hold | confidence | 손으로 얼굴을 만졌어요 / 손끝이 닿은 걸 못 보면 "손이 얼굴 근처에 머물렀어요 (닿았는지는 영상으로 확인해 보세요)"(hold) | 횟수 | null |
| `LONG_SILENCE` | improve 또는 hold | confidence | 두 발화 사이에 N초 쉼이 있었어요 (+ 전환·되말하기 후보 문구, 이때 hold) — 기준표 0.8부터 | 가장 긴 침묵(초) | null |
| `BODY_SWAY` | improve 또는 hold | confidence | 몸이 좌우로 N번 왕복했어요 (N초) / 한 번만 옮겼다 돌아오면 "몸 위치가 한쪽으로 옮겨졌다 돌아왔어요"(hold) — 기준표 0.8부터 | 흔들린 초 | null |
| `FACE_NOT_VISIBLE` | hold | confidence | 얼굴이 화면에 안 보여요 (N초): 이 구간 시선·표정은 판단 보류 | 안 보인 초 | null |
| `GOOD_GESTURE` | good | tone_manner | 이 구간에서 손 움직임이 N회 감지됐어요 (12/1 #147부터. 예전: 청중을 보며 손짓을 섞어 설명했어요) | 손짓 수 | null |
| `SLIDE_STARE` | improve | confidence | 슬라이드 쪽으로 몸을 돌린 N초 중 M초 동안 말했어요 (#147, 감지 칸 `tw`가 있을 때만) | 몸 돌린 초 | null |
| `SLIDE_REF` | good | tone_manner | 슬라이드를 가리키고 바로 청중으로 돌아왔어요 (가리키기 N번) (#147, `tw`·`hy`가 있을 때만) | 가리키기 수 | null |

노션 표와 다른 점 두 가지:
- **`TRAILING_DROP`을 더했다.** 노션 목록에 없던 경고("말끝이 작아져요")다.
- **`FILLER`의 item은 `delivery`(전달력)다.** 기준표에서 군말 지표(`filler_per_min`)가 전달력 점수에 들어가기 때문이다. 멈춤(`hesitation_per_min`)은 시선·안정감(confidence) 그대로다.

`GAZE_AWAY`에는 `direction` 칸(`"down"` / `"up"` / `"side"` / 모르면 `null`)이 더 있다. 위아래는 영상 9(대본을 내려다본 구간)로 부호를 확인했고(머리·눈동자 부호 반대 의심은 확인 중, 구현기록 35), 좌우는 어느 쪽인지 확인하지 못해 `side`로만 낸다.

이름만 정해 둔 것(아직 안 나옴): `MONOTONE` — 노션 2절 그대로(사람이 듣고 표시한 정답이 생기면, 구현기록 69). `BODY_SWAY`·`LONG_SILENCE`는 기준표 0.8부터 나옴(위 표).

## 3-1. 군말 사건 (11/8 추가, 형식 버전은 그대로 1.0)

`events.fillers[]` = `{t, end, word, source}`. `source`가 `"words"`면 받아 적은 낱말("음", "어", 대본에 없는 "그러니까"·"자" 등), `"sound"`면 받아 적기가 지운 "음·어"를 소리로 찾은 것(`word`는 `"(음·어 소리)"`). 소리로 찾는 것은 받아 적은 군말이 있는 10초 구간에서만 한다. `metrics.filler_per_min`은 둘을 합친 값 (구현기록 41). 받아 적은 낱말은 띄어쓰기·문장부호만 떼고 군말 목록과 비교한다. 숫자·%가 붙은 낱말(예: "90 %에"의 '%에')은 군말이 아니다 (구현기록 92).

## 3-2. 메시지 전달 판정의 이유 칸 (PR #111)

`messages.checks[]`의 `reason`은 AI가 쓴 설명이고, `rejected`는 **코드가 판정을 뒤집거나 막은 이유**다. `pass`가 `false`인데 `reason`에는 AI의 "전달했다" 설명이 남는 경우가 있다(인용이 전사문에 없음, 메시지의 숫자를 말하지 않음, 다수결에서 짐). 그래서 **빠뜨린 메시지의 이유를 보여 줄 때는 `rejected`가 비어 있지 않으면 `rejected`를 먼저 쓴다.**

| `rejected` 값 | 뜻 |
|---|---|
| `"인용이 전사문에 없음"` | AI가 지어낸 인용 → 불통과 |
| `"메시지의 숫자(90%)를 말하지 않음 — 일부만 전달"` | 메시지 속 숫자가 인용과 앞뒤 3문장에 없음 |
| `"다수결 n/m"` | 세 번 물어 통과가 과반이 아님. 화면에는 사용자 문구로 바꿔 보여 준다 |
| `""` | 코드가 뒤집지 않음 → `reason` 사용 |

## 4. 문구 바꾼 것 (4절 3~9번)

| # | 바꾼 것 | 어디 |
|---|---|---|
| 3 | 항목 이름 "자신감" → **"시선·안정감"** (키 `confidence`는 그대로) | `rubric.json`, `web/index.html` |
| 4 | "100% 이상이면 만점" → "모두 통과하면 만점", "0.0회/분 이하면 만점" → "한 번도 없으면 만점" | `scoring.target_text` |
| 5 | 몸 흔들림 "0.065배" → "어깨너비의 약 6%" | `scoring.fmt`, `rubric.json`의 `shoulder` |
| 6 | "말이 느려요 (약 189음절/분, 평소 277)" | `scoring._segment_text` |
| 7 | 시선: 방향을 알려 줌 (위 표) | `motion.analyze_motion`, `scoring._segment_text` |
| 8 | 같은 code의 칭찬은 리포트당 2개까지(손짓이 많은 것부터) | `scoring.GOOD_PER_CODE` |
| 9 | 항목마다 가장 약한 지표를 코드가 골라 `items.{id}.focus`에 넣고, AI는 그 지표로만 comment·tip을 쓰게 함. 다른 항목 지표를 말하면 `comment_offtopic` / `tip_offtopic`에 표시(지우지는 않음) | `llm.coach`, `llm._other_item_metric` |

`items.{id}.focus` = `{"metric", "label", "value_text", "target", "score"}`. "이 항목에서 가장 고칠 지표"로 화면에 바로 쓸 수 있다. 1.3부터 항목 점수가 null이거나 가장 낮은 지표도 5점이면 `null`(`scoring.pick_focus`).

같이 고친 것: 얼굴이 안 보인 구간(판단 보류)에는 칭찬을 붙이지 않는다 (구현기록 34의 의심 코드 2번).

## 5. 아직 안 한 것

- ~~4절 1번 군말, 2번 용어~~ → 11/8 완료. 군말은 받아 적은 것 + 말버릇 낱말 + 그 구간에서 소리로 찾은 "음·어"(구현기록 41, `events.fillers[].source`가 `words`/`sound`), 용어는 전사문을 고치지 않고 판정할 때 영어를 한글 소리로 비교(구현기록 40)
- 실패 리포트의 `error.code`는 지금 파이썬 예외 이름(`RuntimeError` 등)이다. 정해 둔 코드는 `MediaUrlExpired`(영상 주소 만료, 새 주소로 다시 요청), `VideoTooLong`·`VideoLengthUnknown`(영상 길이, 다시 요청해도 같음) 세 개. 정해진 목록이 필요하면 말해 달라.

## 형식 1.9 · 메시지 구간 관측

`emphasis[]`는 회차에 저장된 메시지마다 기존 시각·단서에 아래 값을 더한다. 숫자 발언만 있는 행의 `message_id`와 `message_text`는 null이다. 기존 `cue_count`·`aligned`의 의미와 점수는 유지한다. 과거에 저장한 장면은 새 필드가 없을 수 있다.

| 필드 | 의미 |
| --- | --- |
| message_text | 이 회차의 messages.checks에 저장된 메시지 원문 |
| cues_expected / cues_measurable / cues_observed | 후보 4개 / null이 아닌 후보 수 / 참인 후보 수. 내부 진단용 |
| rate_ratio | 구간 음절/초를 겹치지 않는 10초 창의 중앙값으로 나눈 값. 군말 음절과 1초 이상 쉼을 제외. 20음절 미만·비교 불가면 null |
| pause_before | 직전 단어 끝에서 문장 시작까지의 간격(초). 앞 단어가 없으면 null |
| labels | 메시지 숫자, request 발화의 R1 요청 표현, 평가 시작 30초와 종료 60초를 기준으로 수치 전달·요청·도입·마무리를 이 순서로 부여 |
| selected_plan / plan_observation | C9 선택 행동과 관측. 선택 기록이 없으면 둘 다 null |

`context`는 회차별 상황 목록이다. 참여형의 `engagement` 연결(W-E7·W-B2)은 요청 라벨을 만들지 않는다.

### 선택한 행동의 결과 (C9, W-E8 연동)

`coaching_outcomes[]`에는 **회차를 만들 때 선택한** 메시지별 행동과 관측 결과가 한 건씩 들어간다. 백엔드는 `ReportView.scenes.coachingOutcomes[]`로 전달하고 화면은 `messageId`로 연결한다. 선택을 건너뛴 메시지는 목록에서 빠진다. 옛 리포트에 목록이 없으면 빈 목록으로 읽는다.

| 엔진 필드 | 리포트에서 읽는 방법 |
| --- | --- |
| `message_id` | 해당 회차에 고정한 메시지 ID |
| `selected_plan` | 선택한 `kind`, 안내 문구 `instruction`, 대본 인용 `anchor_text` |
| `plan_observation` | `status`는 `OBSERVED`, `NOT_OBSERVED`, `UNAVAILABLE` 중 하나. `value`, `unit`, `reason`은 관측 결과에 따라 null일 수 있다. |
| `t0`, `t1` | 원본 영상에서 메시지 구간의 시작·끝(초). 구간을 찾지 못하면 둘 다 null이며 영상 이동을 제공하지 않는다. |

아래는 쉼을 선택한 메시지가 1차 녹화에서 발견되지 않은 경우다. 화면에는 고른 행동과 보류 이유를 보여 준다. 영상 시각이 있는 `emphasis` 행은 추가하지 않는다.

```json
{
  "coaching_outcomes": [
    {
      "message_id": "M1",
      "selected_plan": {
        "kind": "PAUSE",
        "instruction": "두 문장 사이에서 잠깐 쉬어 보세요.",
        "anchor_text": "정답률 기준은 95% 이상입니다. 미달 항목은 확대하지 않습니다."
      },
      "plan_observation": {
        "status": "UNAVAILABLE",
        "value": null,
        "unit": null,
        "reason": "이 회차에서 이 메시지를 말한 구간을 찾지 못했어요."
      },
      "t0": null,
      "t1": null
    }
  ]
}
```
