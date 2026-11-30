"""비교용 쉼·조음 속도·강약 변화(audio.fluency_prosody) 시험 — 점수 밖 지표.

판정(만든 소리 배열로 값을 손으로 계산해 맞댐):
  1. 0.25초 이상 무음만 쉼으로 셈(0.2초는 안 셈), 쉼 앞 단어가 . ? ! , 로 끝나면 경계, 아니면 절 안쪽
  2. 조음 속도 = 군말 뺀 음절 ÷ (첫말~끝말 − 쉼 합), 단위·뺀 시간이 함께 나옴
  3. 강약 변화는 마이크 음량을 통째로 올려도(모든 dB +10) 같은 값
  4. 단어가 없으면 모두 None
"""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import audio as A  # noqa: E402

bad = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got)
    if not ok:
        bad.append(name)


# 10초, 10ms 프레임. 말소리: 0~3초, (0.2초 쉼) 3.2~5초, (0.5초 쉼) 5.5~7초, (1.0초 쉼) 8~10초
n = 1000
voiced = np.zeros(n, bool)
for a, b in [(0, 3.0), (3.2, 5.0), (5.5, 7.0), (8.0, 10.0)]:
    voiced[int(a * 100):int(b * 100)] = True
db = np.where(voiced, 60.0, 20.0) + 4.0 * np.sin(np.arange(n) / 100 * 2 * np.pi / 1.5)  # 1.5초 주기로 ±4dB 오르내리는 말소리
words = [{"start": 0.0, "end": 3.0, "word": "안녕하십니까"}, {"start": 3.2, "end": 5.0, "word": "저희는"},
         {"start": 5.5, "end": 7.0, "word": "제안합니다."}, {"start": 7.6, "end": 7.9, "word": "음"},
         {"start": 8.0, "end": 10.0, "word": "감사합니다"}]
o = A.fluency_prosody(words, db, voiced)
p, ar, lv = o["pauses"], o["articulation"], o["loudness_variation"]
check("쉼 수(0.2초는 안 셈)", p["count"], 2)
check("안쪽 1(저희는 뒤) · 경계 1(제안합니다. 뒤)", (p["within"], p["between"]), (1, 1))
check("쉼 중앙값", p["median_sec"], 0.75)
check("100ms 쉼은 3개", p["count_100ms"], 3)
# 음절: 안녕하십니까 6 + 저희는 3 + 제안합니다 5 + 감사합니다 5 = 19 (군말 '음' 뺌), 말한 시간 10 − 1.5 = 8.5초
check("조음 속도·단위·뺀 시간", (ar["rate"], ar["unit"], ar["excluded_pause_sec"], ar["phonation_sec"]), (round(19 / 8.5, 2), "음절/초", 1.5, 8.5))
lv2 = A.fluency_prosody(words, db + 10, voiced)["loudness_variation"]
check("강약 변화가 잡힘(표준편차 > 2dB)", lv["sd_db"] > 2, True)
check("마이크 음량을 올려도 강약 변화 같음", (lv["sd_db"], lv["range_db"]), (lv2["sd_db"], lv2["range_db"]))
check("단어 없으면 None", A.fluency_prosody([], db, voiced), {"pauses": None, "articulation": None, "loudness_variation": None})
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
