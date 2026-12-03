# Q&A 음성 연결 형식 (화면용) — 초안, 2026-12-01

이벤트 형식은 `frontend/src/types/qa.ts`를 따른다. 회차 번호를 받을 수 있는 화면은 종료할 때 `report_ack: true`를 보낸다.
상태: 팀 서버에 배포됨, **내부 문답 검증 완료(배포 담당 확인), 외부 화면 연결 대기.** 허용 화면 주소는 적용됨(g3-1-manifests#22). 외부 Ingress에는 아직 Q&A 경로가 없습니다. 화면 담당과 확정이 필요합니다.

## 1. 접속
| 항목 | 값 |
|---|---|
| 주소 (제안) | `wss://g3-1.skala-gj.com/qa/ws/voice` (서버는 `/qa/ws/voice`, `/ws/voice` 둘 다 받음) |
| 인증 | **일회용 접속권.** 서버 공용 `QA_TOKEN`은 브라우저에 주지 않음 |

```
화면 → 백엔드: POST /api/proposals/{proposalId}/live/{liveId}/qa-ticket   (화면 담당 제안, 백엔드 API는 아직 없음)
                백엔드는 해당 발표의 접근 권한을 확인한 뒤 아래를 부름. talk_id = liveId
백엔드 → Q&A:  POST /api/talk/{talk_id}/ticket   (X-QA-Token) → {"ticket": "...", "expires_in": 120}
백엔드 → 화면: {"ticket": "...", "expiresIn": 120}                          (Q&A의 expires_in을 옮김)
화면 → Q&A:    WebSocket 연결 후 첫 메시지 {"cmd":"AUTH","ticket":"..."}   (주소에 넣지 않음 → 접속 기록에 안 남음)
```
- 접속권은 **120초, 한 번**만. 다시 접속하려면 새로 받습니다.
- `409 unknown_talk`: Q&A가 그 발표를 모름(재시작·6시간 미사용) → 백엔드가 `start` → 최종 전사 `end` → 재료를 다시 보낸 뒤 접속권 요청.

### 외부 경로를 열 때 (배포 담당 안내)
`/qa/ws/voice` **하나만** `Exact`로 `qa-service:8080`에 연결하고 rewrite 없이 전달합니다. 팀 Ingress의 read/send timeout(3600초), Basic 인증, IP 허용 목록이 적용됩니다. 개통 뒤 **허용된 네트워크에서 팀 도메인에 로그인한 실제 브라우저로** 101 업그레이드와 첫 질문 수신까지 확인합니다.

## 2. 화면 → 서버 (JSON 글자 메시지)
| 메시지 | 언제 |
|---|---|
| `{"cmd":"AUTH","ticket":"…"}` | 연결 직후 첫 메시지 (10초 안) |
| `{"cmd":"START","my_questions":["…"]}` | 연습 시작. `my_questions`는 '내가 추가한 질문'(최대 20개, 없으면 생략). `single_interviewer: true`를 보내면 한 명의 면접관이 모든 평가 분야의 질문을 같은 목소리로 읽음 |
| `{"cmd":"START_ANSWER"}` | `AGENT_SPEAKING done`을 받은 뒤 |
| (바이너리) 마이크 소리 | `START_ANSWER` 뒤. **PCM16 little-endian, 모노, 16,000Hz**. 100ms(3,200바이트)씩 권장, 한 번에 최대 64,000바이트. 말이 없어도 계속 보냄 |
| `{"cmd":"FINISH_ANSWER"}` | [답변 끝내기] |
| `{"cmd":"END_SESSION"}` | 연습 끝 (화면의 남은 시간이 0이 될 때 포함) |
| `{"cmd":"END_SESSION","report_ack":true}` | 종료를 접수한 발표 건과 회차를 `SESSION_ENDING`으로 받음. 마이크 전송은 종료 명령과 함께 멈추고, 접수를 받은 뒤 소켓을 닫음 |

지금 화면의 `send(command: QaCommand)`는 글자만 받습니다. 위처럼 `{"cmd": …}` JSON으로 감싸면 됩니다.

## 3. 서버 → 화면
- JSON 이벤트는 `types/qa.ts`를 따릅니다. `evaluator`는 `security`·`tech`·`business`·`price`. **꼬리질문·끼어들기·다시 읽기는 앞 질문의 위원을 그대로** 보냅니다.
- `{"type":"SESSION_ENDING","talk_id":"a1","practice":2}`는 `report_ack: true`를 요청한 화면에만 돌아옵니다. `practice`가 숫자면 서버가 해당 회차를 먼저 접수한 것이므로 백엔드를 통해 그 회차를 조회합니다. 최종 전사나 채점 중이면 `grading`입니다. 본 질문에 채점할 녹음이나 기록 없이 끝나면 `practice: null`입니다.
- 바이너리: **AI 목소리 PCM16 little-endian, 모노, 24,000Hz.** 받은 조각을 이어서 재생.
- 질문 하나의 순서: `AGENT_THINKING` → `QUESTION_STARTED` → `AGENT_SPEAKING started` → (소리) → `synth_done` → `done`
- `done`은 **서버가 소리 길이로 계산해** 보냅니다. 화면 재생이 늦으면 말씀해 주세요(화면이 재생 끝을 알리는 방식으로 바꿀 수 있음).
- 답변: `USER_SPEAKING partial`(약 4초마다) → [답변 끝] → `AGENT_THINKING` → `ANSWER_COMPLETED` → 다음 질문
- 끼어들기: `AGENT_INTERJECTED` → `AGENT_THINKING` → `QUESTION_STARTED (interjection: true)`. **이때 화면은 마이크 전송을 멈춤.**
- 아무 말도 안 들리거나 받아쓰기가 실패하면: 같은 질문을 `repeat: true`로 다시.
- `ERROR`: 연습을 이어갈 수 없음 (화면은 연결을 닫음).

## 4. 화면에서 할 일
1. `qaTransport.ts`의 실제 연결(접속권 → AUTH → 명령·소리) 만들고 `IS_QA_AVAILABLE` 켜기
2. 마이크: AudioWorklet → 16kHz PCM16
3. AI 목소리: 24kHz PCM16 이어 재생 (에코 제거 켜기)

## 5. 서버 설정
`QA_TOKEN`, `OPENAI_API_KEY` / `QA_STT=openai`(기본)·`gpu`(+`QA_STT_URL`, `QA_STT_MODEL`) / `QA_TTS_VOICE` / `QA_ALLOWED_ORIGINS`(쉼표 목록, 서비스 주소를 넣길 권장).
**`gpu`를 쓰려면** `whisper-gpu`의 NetworkPolicy에 `qa-service`를 추가해야 합니다(지금은 `analysis-engine`만 허용). GPU가 바쁘면 503 → 짧게 재시도, 계속 바쁘면 그 답변은 같은 질문을 다시 읽습니다. **GPU 방식은 실제 서버로 시험하지 않았습니다.**

## 6. 결과 가져오기
`GET /api/talk/{talk_id}/answers` (X-QA-Token) → 질문·답변·판정·다음 질문·시간. 회차별 리포트의 조회 방법은 [리포트 API](QA_REPORT_API.md)에 있습니다.
- 연습이 끝날 때 답변 중이던 말은 `unfinished: true`, `next: ""`로 남습니다([답변 끝]을 누른 뒤였다면 `false`). `stt_failed: true`면 일부 말을 받아쓰지 못한 것입니다.
- `END_SESSION` 직후에는 마지막 받아쓰기 때문에 이 항목이 잠깐(최대 8초) 늦게 보일 수 있습니다.

### 내가 추가한 질문의 준비된 답 (리포트용)
연습을 시작하면 추가한 질문마다 **자료에서 답을 뒤에서 찾습니다**(질문은 기다리지 않음). 연습 화면에는 보내지 않고 `GET /api/talk/{talk_id}/answers`에만 있습니다.
```json
{"turns": [{"question": "…", "answer": "…", "mine": true}],
 "my_questions": [{"question": "…", "asked": true, "status": "ready", "found": true, "model_answer": "…",
                   "evidence": [{"source": "제안서", "quote": "…"}], "missing": "", "note": "", "needs_check": false}]}
```
- `asked: false` = 시간이 모자라 못 물은 질문(답은 준비됨). `status`: `preparing`·`ready`·`failed`(다음 연습 때 다시 시도).
- `found: false` = **업체 자료(제안서·발표)에 답이 없음.** 지어내지 않습니다. `evidence`의 출처는 코드가 원문에서 확인한 것입니다. RFP 문장만으로는 답이 되지 않습니다.
- `needs_check: true` = 자료끼리 값이 다르거나(`note`), 근거 문장에 없는 숫자가 답에 있음. **확정된 답으로 보여 주지 마세요.**
- 서버 메모리에만 있습니다(재시작하면 사라짐). **화면의 질의응답 리포트는 아직 없어, 백엔드·화면이 이 값을 가져가 보여 줘야 합니다.**


## 정적 대응
답하는 중 소리가 7초 이상 없으면 같은 질문을 다시 읽습니다: `QUESTION_STARTED`(`repeat: true`, 본문 "질문을 다시 말씀드리겠습니다. {질문}"). 별도 이벤트는 없고, 앞서 한 말은 서버가 이어서 받습니다. 같은 질문에서 두 번째 7초 정적은, 말한 것이 있으면 답변 끝으로, 아무것도 없으면 다음 질문(`QUESTION_STARTED`, 본문 "답변이 없으셔서 다음 질문으로 넘어가겠습니다. {다음 질문}")으로 처리됩니다. 화면은 따로 할 일이 없고(다시 읽기와 새 질문이 평소처럼 옴), 원하면 "아는 부분만 말씀하셔도 돼요" 같은 안내를 **화면 힌트**로 보여 줄 수 있습니다.

## 연습 질문과 마이크 확인 (선택)
`START`에 `"warmup": true`를 보내면 마이크 확인("안녕하세요"라고 말하게 함) → 일반 연습 질문 2개 → 본 질문 순서로 진행합니다. `"mic_test": true`만 보내면 마이크 확인만 합니다. 안 보내면 이전처럼 바로 본 질문입니다. 연습이 끝나면 연습 얘기 없이 바로 본 질문을 합니다. 연습 질문에서도 소리가 7초 없으면 이유(마이크 소리가 들어오지 않았어요 등)를 말하고 같은 질문을 다시 합니다(`warmup: true`, `repeat: true`). 세 번 연속 못 들으면 `ERROR`로 끝납니다.
- 연습 단계의 `QUESTION_STARTED`에는 `"warmup": true`가 붙습니다(본 질문은 `false`). 연습 답변은 채점·리포트·다시 출제 기록에 들어가지 않습니다.
- 답을 받아쓰면 `ANSWER_COMPLETED`로 들린 말이 돌아옵니다(마이크 확인 화면에 보여 줄 수 있음).
- 못 들으면 이유(소리 없음·작음·너무 짧음 등)를 말하고 같은 질문을 다시 합니다. 연속 세 번 못 들으면 마이크 확인 안내와 함께 끝납니다.

## 7. 서버의 제한 (2026-12-03)
- **소리 속도:** 실제 말하는 속도의 1.5배(+3초 여유)보다 빨리 도착한 소리는 버립니다. 마이크 소리를 100ms씩 실시간으로 보내면 영향이 없습니다(한꺼번에 몰아 보내면 일부가 버려짐).
- **받아쓰기 동시 수:** 서버 전체에서 8개까지 동시에 처리하고 나머지는 기다립니다.
- **접속권:** 한 발표의 안 쓴 접속권은 5개까지, 넘으면 `429 too_many_tickets`.
- **발표를 지우면(`DELETE /api/talk/{id}`)** 그 발표의 연습 연결·준비 작업·안 쓴 접속권이 함께 멈추고, 그 뒤에는 새 채점이 시작되지 않습니다.
