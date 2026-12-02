"""발표 시작 전 점검 대화 빼기 + 평가할 발표 발화가 부족하면 총점 보류 (12/2 지원 님 요청, 구현기록 204).

왜: 운영 회차 13(39.1초)에서 녹화 시작 직후 "마이크가 안 켜진 거 아니에요?", "마이크 권한 설정 다 되어 있는데 왜 안 되냐?" 같은
    점검 대화가 발표 발화로 채점돼 총점 85점이 나왔다. 발표를 안 했는데 점수가 나오면 사용자가 점수를 믿지 못한다.
무엇을:
  ① split: 녹화 맨 앞에서 이어지는 점검 문장(마이크·권한·설정·소리·카메라·녹화·테스트…)과 짧은 맞장구("네", "음")를
     "발표 시작 전"으로 보고, 처음으로 점검이 아닌 문장이 나오는 시각부터를 발표로 본다. 발표 중간의 점검 말은 건드리지 않는다
     (중간에 "마이크 잘 들리시나요"를 말해도 발표의 일부 — 지우면 시간이 비어 멈춤으로 잡힌다)
  ② hold: 발표 시작 뒤 실제로 말한 시간이 MIN_SPEECH_SEC보다 짧으면 총점을 내지 않는다(측정 보류)
한계: 낱말 목록으로 찾는다 — 목록에 없는 점검 말("이거 괜찮아요?")은 발표로 본다. 장치 낱말·점검 말투가 없으면 남긴다(#236 리뷰 P1). 점검 말로 시작하는 진짜 발표 첫 문장
      ("오늘 보안 설정 방안을 말씀드리겠습니다")을 빼지 않도록 발표 시작 말(안녕하십니까·말씀드리·제안·발표를 시작)이 있으면 발표로 본다
"""
import re

# 점검 대화: 녹화 장치를 말하거나(DEVICE) 점검 말투(CHECK)일 때만 [설계값: 회차 13 전사 6구간 + 흔한 녹화 점검 말]
# 권한·설정·테스트 같은 주제 낱말만으로는 빼지 않는다 — "권한 관리는 역할별로 나누고…", "보안 설정은 관리자 승인 뒤에만…"처럼
# 첫 인사 없이 시작한 기술 발표 첫 문장이 빠졌다(#236 지원 님 리뷰 P1). 애매하면 발표로 남긴다
DEVICE = re.compile(r"마이크|카메라|웹캠|스피커|이어폰|헤드셋|화면\s*공유|녹화\s*(가|는|이|버튼|시작|중|돼|되|됐)|"
                    r"소리\s*(가|는|가요|안|크|작|들|나)|음량|볼륨")
CHECK = re.compile(r"안\s*들리|들리(나|세요|시나|시죠|니|냐|는지|면)|켜(져|졌|진\s*거|진거|지나|지는지|야\s*돼)|꺼(져|졌|진\s*거)|"
                   r"왜\s*안\s*(돼|되)|됐나요?|되나요|된\s*거\s*(맞|야|예)|잠깐만|시작\s*(해도|할까요?|눌러)|다시\s*눌러")
# 발표가 시작됐다는 말: 이 말이 있으면 점검 낱말이 있어도 발표 문장으로 본다
START = re.compile(r"안녕하(십니까|세요)|말씀드리|제안(드|을|하)|발표(를|\s*시작하겠)|소개하겠|시작하겠습니다")
FILLER_ONLY = re.compile(r"^(네|예|음|어|아|자|그|저기|잠시만)[\s.,?!]*$")
MIN_SPEECH_SEC = 30.0  # 총점을 낼 최소 발표 말소리(초) [설계값: 30초 = 질문 하나 답할 정도. 실제 발표는 3~15분, 회차 13은 점검 뺀 뒤 수 초]
HOLD_MESSAGE = "평가할 발표 발화가 부족해요"


def is_setup(text):
    """문장 하나가 녹화 점검 말인가(발표 시작 말이 있으면 아님)."""
    t = (text or "").strip()
    if not t:
        return True
    if START.search(t):
        return False
    return bool(DEVICE.search(t) or CHECK.search(t) or FILLER_ONLY.match(t))


def split(sents):
    """문장 목록(시간순) → (발표 시작 시각 또는 None, 앞에서 뺀 점검 문장 목록).

    맨 앞부터 점검 문장이 이어지는 동안만 뺀다. 첫 문장이 점검이 아니면 (None, []) — 예전과 같음.
    모든 문장이 점검이면 시작 시각은 마지막 문장의 끝(발표 발화 0초)."""
    pre = []
    for s in sents or []:
        if not is_setup(s.get("text")):
            return (s["start"] if pre else None), pre
        pre.append(s)
    return ((pre[-1]["end"] if pre else None), pre)


def drop_before(words, start):
    """start 앞에 시작한 단어를 뺀 목록. start가 None이면 그대로."""
    if start is None:
        return list(words or [])
    return [w for w in words or [] if w["start"] >= start - 1e-6]


def hold(speech_sec):
    """총점 보류 정보 또는 None. speech_sec = 발표 시작 뒤 실제로 말한 초."""
    if speech_sec >= MIN_SPEECH_SEC:
        return None
    return {"reason": "short_speech", "speech_sec": round(speech_sec, 1), "min_sec": MIN_SPEECH_SEC, "message": HOLD_MESSAGE}
