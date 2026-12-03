"""맥락 판정 시험 — 구현기록 180 (얼굴 만지기·마이크·슬라이드 쪽·쉼 맥락).

합성 장면으로 규칙 하나씩 확인한다. 사용: .venv/bin/python tools/test_context_motion.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import motion, pause_context, scoring  # noqa: E402

RUB = json.loads((ROOT / "rubric.json").read_text(encoding="utf-8"))
R = RUB["motion_rules"]
ok = fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
        print("통과", name)
    else:
        fail += 1
        print("실패", name)


def frame(t, lw=(0.40, 0.70), rw=(0.60, 0.70), hd=None, tw=0.0, hy=0.75):
    """어깨너비 0.2(ls 0.6, rs 0.4), 코 (0.5, 0.2). 손목 기본값은 허리 높이."""
    f = {"t": round(t, 2), "pose": True, "face": True, "nose": [0.5, 0.2], "ls": [0.6, 0.35], "rs": [0.4, 0.35],
         "lw": list(lw), "rw": list(rw), "lwVis": 1.0, "rwVis": 1.0, "tw": tw, "hy": hy}
    if hd is not None:
        f["hd"] = hd
    return f


def seq(sec, **kw):
    return [frame(i / 10, **kw) for i in range(int(sec * 10))]


# 손 요약: [손목 x, y, 쥔 정도, 손끝 x, y]
MIC = [0.50, 0.40, 0.9, 0.50, 0.30]        # 쥔 손, 중심 (0.5, 0.35): 코 아래 ~ 어깨 아래 → 마이크
CHEEK = [0.56, 0.32, 1.8, 0.54, 0.25]      # 편 손, 손끝이 코에서 0.064/0.2 = 0.32 어깨너비, 코보다 아래(뺨)
EYE = [0.56, 0.25, 1.8, 0.54, 0.15]        # 편 손, 손끝이 코보다 위(눈·이마)
WAIST = [0.40, 0.70, 1.8, 0.40, 0.62]      # 허리 손

# 1) 손 요약이 없으면 None → 예전 손목 규칙
check("hd 칸 없음 → 예전 규칙(None)", motion.face_touch_events(seq(2), R) is None)

# 2) 뺨 만지기 1초 → 한 번
fs = seq(1, hd=[WAIST]) + seq(1, hd=[CHEEK, WAIST], rw=(0.56, 0.32)) + seq(1, hd=[WAIST])
for i, f in enumerate(fs):
    f["t"] = i / 10
touches, mics, sess = motion.face_touch_events(fs, R)
check("손끝 뺨 1초 → 만지기 1번", len(touches) == 1 and not sess)

# 3) 마이크를 입 앞에 3초 → 만지기 0, 마이크 1구간(손목은 코 0.2 어깨너비 거리라 예전 규칙이면 만지기)
fs = seq(3, hd=[MIC, WAIST], rw=(0.50, 0.40))
touches, mics, sess = motion.face_touch_events(fs, R)
check("마이크 쥔 손 3초 → 만지기 0, 마이크 1", len(touches) == 0 and len(mics) == 1)

# 4) 박수: 두 손목이 얼굴 앞, 손 모델은 못 찾음 → 만지기 0
fs = seq(1.5, hd=[], lw=(0.48, 0.25), rw=(0.52, 0.25))
check("두 손목 얼굴 앞(박수) → 만지기 0", len(motion.face_touch_events(fs, R)[0]) == 0)

# 4-1) 박수: 두 손목이 얼굴 앞이고 손끝이 코에 닿아도 → 만지기 0
fs = seq(1.5, hd=[[0.47, 0.30, 1.9, 0.50, 0.21]], lw=(0.45, 0.30), rw=(0.55, 0.30))
check("두 손목 얼굴 앞 + 손끝 닿음(박수) → 만지기 0", len(motion.face_touch_events(fs, R)[0]) == 0)

# 5) 한 손목이 얼굴 앞인데 그 손을 손 모델이 못 찾음 → 손목 규칙으로 만지기
fs = seq(1, hd=[WAIST], rw=(0.55, 0.28))
check("한 손목 얼굴 앞, 손 못 찾음 → 만지기 1", len(motion.face_touch_events(fs, R)[0]) == 1)

# 6) 마이크 든 발표(25초) + 뺨(코 아래) 만지기 → 세지 않음, 눈(코 위) → 셈
mic_part = seq(25, hd=[MIC, WAIST], rw=(0.50, 0.40))
cheek = [frame(25 + i / 10, hd=[MIC, CHEEK], rw=(0.50, 0.40)) for i in range(10)]
eye = [frame(26 + i / 10, hd=[MIC, EYE], rw=(0.50, 0.40)) for i in range(10)]
tail = [frame(27 + i / 10, hd=[MIC, WAIST], rw=(0.50, 0.40)) for i in range(10)]
touches, mics, sess = motion.face_touch_events(mic_part + cheek + eye + tail, R)
check("마이크 든 발표 판정(합 20초+)", sess)
check("마이크 든 발표: 뺨은 안 세고 눈은 셈 → 1번(26초)", len(touches) == 1 and abs(touches[0]["start"] - 26) < 0.15)

# 7) 슬라이드: 화면 오른쪽(+x). 20초 중 3~5초 돌아 가리킴(참조) + 7~13초 돎(오래 봄).
#    몸 방향 기준은 영상 중앙값이라 돈 시간이 절반을 넘으면 기준이 돌아간 쪽이 된다 — 시험도 돈 시간을 절반 아래로
fs = seq(20)
for f in fs[30:50]:
    f["tw"], f["lw"] = 35.0, [0.85, 0.40]         # 왼 손목이 왼어깨(0.6) 바깥 0.25 = 1.25 어깨너비, 엉덩이(0.75)보다 위
for f in fs[70:130]:
    f["tw"] = 35.0
sl = motion.slide_events(fs, R)
kinds = [lk["kind"] for lk in sl["looks"]]
check("슬라이드 쪽 = 오른쪽", sl["side"] == "right")
check("가리키기 1번(3~5초)", len(sl["points"]) == 1 and abs(sl["points"][0]["start"] - 3) < 0.15)
check("2초 보고 돌아옴 = 참조, 6초 = 오래 봄", kinds == ["ref", "long"])

# 8) 두 팔 벌림은 가리키기 아님
fs = seq(3, lw=(0.85, 0.40), rw=(0.15, 0.40))
check("두 팔 벌림 → 가리키기 0", len(motion.slide_events(fs, R)["points"]) == 0)

# 9) tw 칸 없으면 None
fs = seq(2)
for f in fs:
    del f["tw"]
check("tw 칸 없음 → None", motion.slide_events(fs, R) is None)

# 10) 쉼 맥락
sents = [{"start": 0, "end": 3, "text": "안녕하십니까 큐랩입니다."},
         {"start": 4, "end": 8, "text": "하루 370통이 줄어듭니다."},
         {"start": 12, "end": 15, "text": "마지막으로 요청드립니다."},
         {"start": 16, "end": 18, "text": "감사합니다. 질문 받겠습니다."},
         {"start": 25, "end": 28, "text": "안녕하십니까 큐랩입니다."},
         {"start": 32, "end": 35, "text": "개인정보는 밖으로 나가지 않습니다."}]
ctx = [pause_context.classify({"start": a, "end": b}, sents) for a, b in ((8, 12), (18, 25), (28, 32))]
check("전환 쉼·끝난 뒤·그냥 쉼", ctx == ["transition", "end", "pause"])
restart_sents = sents[:3] + [{"start": 20, "end": 24, "text": "하루 370통이 줄어듭니다."}]
check("앞서 한 말을 다시 → 처음부터 다시", pause_context.classify({"start": 15, "end": 20}, restart_sents) == "restart")

# 11) 구간 지적: 맥락이 end면 LONG_SILENCE 안 냄, pause면 냄
aev = {"long_silences": [{"start": 18.2, "end": 24.8}, {"start": 28.2, "end": 31.9}], "hesitations": [], "rate_windows": []}
pause_context.annotate(aev, sents)
codes = [(f["code"], f["start"]) for f in scoring.find_segments(aev, {}, 40, RUB)]
check("끝난 뒤 쉼은 지적 안 함, 그냥 쉼은 지적", codes == [("LONG_SILENCE", 20.0)])

# 12) 구간 지적: 슬라이드 오래 봄 → SLIDE_STARE(시선 이탈 대신), 가리키고 짧게 봄 → SLIDE_REF
mev = {"slide": {"side": "right", "points": [{"start": 21.0, "end": 22.0}],
                 "looks": [{"start": 3.0, "end": 9.0, "kind": "long"}, {"start": 20.5, "end": 22.5, "kind": "ref"}]},
       "gaze_away": [{"start": 3.0, "end": 9.0, "dir": "side"}], "unobserved": [], "gestures": [], "face_touches": [], "sways": []}
fs2 = scoring.find_segments({"rate_windows": []}, mev, 30, RUB)
codes = [(f["code"], f["start"], f["text"]) for f in fs2]
check("오래 봄 → SLIDE_STARE, GAZE_AWAY 없음", ("SLIDE_STARE", 0.0, "슬라이드 쪽으로 몸을 돌린 채 6.0초 동안 말했어요") in codes and not any(c == "GAZE_AWAY" for c, *_ in codes))
check("가리키고 짧게 봄 → SLIDE_REF", any(c == "SLIDE_REF" and a == 20.0 for c, a, _ in codes))

# 13) 관측 문구·확인 단계(구현기록 181)
def segs(aev, mev, dur=40):
    return scoring.find_segments({"rate_windows": [], **aev}, {"unobserved": [], "gaze_away": [], "gestures": [], "face_touches": [], "sways": [], **mev}, dur, RUB)

for name, event in [("손목", {"kind": "near"}), ("손끝", {"kind": "tip"}), ("옛 입력", {})]:
    touch = {"start": 3, "end": 4, **event}
    face, = segs({}, {"face_touches": [touch]})
    check(f"{name} 관측은 접촉 판단 보류, 시각 보존",
          face["code"] == "FACE_TOUCH" and face["type"] == "hold" and face["events"] == [touch]
          and "만졌어요" not in face["text"] and "영상" in face["tip"])
mic_touch = {"start": 3, "end": 4, "kind": "tip"}
near_touch = {"start": 11, "end": 12, "kind": "near"}
face, = segs({}, {"face_touches": [mic_touch, near_touch], "mic_holds": [{"start": 2, "end": 5}]})
check("마이크와 겹친 손끝 및 이웃 창 손목 → 한 건 보류·원래 시각 보존",
      face["type"] == "hold" and face["events"] == [mic_touch, near_touch] and face["value"] == 2)
old = dict(face, type="improve", text="손으로 얼굴을 만졌어요", tip="손은 허리 높이에 두세요", slide=2)
other = {"code": "GAZE_AWAY", "type": "improve"}
restored = scoring.review_saved_face_touches([old, other])
check("옛 지적 다시 채점 → 같은 보류 문구·기타 필드 유지",
      restored == [dict(face, slide=2), other] and old["type"] == "improve")
check("두 번 다시 채점해도 같은 결과", scoring.review_saved_face_touches(restored) == restored)
f3 = segs({}, {"sways": [{"start": 0, "end": 20, "value": 0.2, "swings": 4}]})
check("왕복 4번 → '좌우로 4번 왕복' · 고칠 점", f3[0]["text"] == "몸이 좌우로 4번 왕복했어요 (20초)" and f3[0]["type"] == "improve")
f4 = segs({}, {"sways": [{"start": 0, "end": 10, "value": 0.2, "swings": 1}]})
check("왕복 1번 → '한쪽으로 옮겨졌다 돌아왔어요' · 확인", f4[0]["text"].startswith("몸 위치가 한쪽으로") and f4[0]["type"] == "hold")
aev2 = {"long_silences": [{"start": 8.2, "end": 11.9}], "hesitations": []}
pause_context.annotate(aev2, sents)
f5 = segs(aev2, {})
check("전환 앞 쉼 → 관측 + 전환 후보 · 확인", f5[0]["text"] == "두 발화 사이에 3.7초 쉼이 있었어요 · 다음 부분으로 넘어가기 직전이에요(전환 후보)" and f5[0]["type"] == "hold")
f6 = segs({}, {"gestures": [{"t": 2.0}, {"t": 5.0}]})
check("손짓 칭찬 → '손 움직임이 2회 감지됐어요'", f6[0]["text"] == "이 구간에서 손 움직임이 2회 감지됐어요")
mev3 = {"slide": {"side": "right", "points": [], "looks": [{"start": 3.0, "end": 9.0, "kind": "long", "speech_ratio": 0.1}]}}
check("말 안 하며 슬라이드 본 것 → SLIDE_STARE 없음", not any(f["code"] == "SLIDE_STARE" for f in segs({}, mev3)))
rate = {"rate_windows": [{"start": w, "end": w + 10, "spm": 300} for w in range(0, 60, 10)] + [{"start": 60, "end": 70, "spm": 420}]}
f7 = [f for f in segs(rate, {}, 70) if f["code"] == "FAST_SPEECH"]
check("속도 → 사실만 '이 구간 말 속도 약 420음절/분 · 이번 발표 평균 300'", f7 and f7[0]["text"] == "이 구간 말 속도 약 420음절/분 · 이번 발표 평균 300")

# 13-1) 몸은 돌았어도 얼굴이 정면(청중)이면 슬라이드 보기가 아님
fs = seq(20)
for f in fs[30:80]:
    f["tw"] = 35.0
for f in fs[30:55]:
    f["face"], f["yaw"], f["pitch"] = False, None, None          # 3~5.5초: 크게 돌아 얼굴 못 찾음 → 슬라이드 쪽
for f in fs[55:80]:
    f["yaw"], f["pitch"] = 0.0, 0.0                              # 5.5~8초: 몸은 돌았지만 얼굴은 정면
for f in fs[:30] + fs[80:]:
    f["yaw"], f["pitch"] = 0.0, 0.0
lk = motion.slide_events(fs, R)["looks"]
check("얼굴이 정면인 2.5초는 빼고 3~5.5초만 슬라이드 쪽", len(lk) == 1 and abs(lk[0]["end"] - 5.5) < 0.15)

# 14) 말한 시간 따로, 가리키기·몸 돌림 순서 (구현기록 183)
mev4 = {"slide": {"side": "right", "points": [], "looks": [{"start": 3.0, "end": 10.0, "kind": "long", "speech_ratio": 0.6, "speech_sec": 4.2}]}}
f8 = [f for f in segs({}, mev4) if f["code"] == "SLIDE_STARE"]
check("돌린 7초 중 말한 4.2초를 따로", f8 and f8[0]["text"] == "슬라이드 쪽으로 몸을 돌린 7.0초 중 4.2초 동안 말했어요")
ok_order = {"slide": {"side": "right", "points": [{"start": 21.0, "end": 22.0}], "looks": [{"start": 20.5, "end": 23.0, "kind": "ref"}]}}
f9 = [f for f in segs({}, ok_order) if f["code"] == "SLIDE_REF"]
check("돌고 → 가리키고 → 1초 뒤 돌아옴 → 칭찬, 순서 기록", f9 and f9[0]["events"][0]["point"] == [21.0, 22.0] and f9[0]["events"][0]["turn"] == [20.5, 23.0])
face_front = {"slide": {"side": "right", "points": [{"start": 21.0, "end": 22.0}], "looks": [],
              "turns": [{"start": 20.5, "end": 23.0, "kind": "ref"}]}}
check("얼굴은 청중에 둔 채 몸만 돌려 가리키고 돌아옴 → 칭찬", any(f["code"] == "SLIDE_REF" for f in segs({}, face_front)))
late_point = {"slide": {"side": "right", "points": [{"start": 25.0, "end": 26.0}], "looks": [{"start": 20.5, "end": 22.5, "kind": "ref"}]}}
check("이미 돌아온 뒤 가리킴 → 칭찬 안 함", not any(f["code"] == "SLIDE_REF" for f in segs({}, late_point)))
early_point = {"slide": {"side": "right", "points": [{"start": 15.0, "end": 16.0}], "looks": [{"start": 20.5, "end": 22.5, "kind": "ref"}]}}
check("돌기 4초 전에 가리킴(다른 동작) → 칭찬 안 함", not any(f["code"] == "SLIDE_REF" for f in segs({}, early_point)))

# 정면 복귀를 감지했을 때만 가리키고 돌아왔다고 판정한다.
fs = seq(30)
for f in fs[20:40]:
    f["tw"], f["lw"] = 35.0, [0.85, 0.40]
for samples, end, kind in ((fs, 4.0, "ref"), (fs[:40] + fs[60:], 3.9, "partial"),
                           (fs[:40] + [{**fs[40], "tw": None}] + fs[41:], 4.0, "partial")):
    slide = motion.slide_events(samples, R)
    check(f"몸 돌림 2~{end}초 ({kind})", slide["turns"] == [{"start": 2.0, "end": end, "kind": kind}])
    check(f"정면 복귀 관찰 여부로 SLIDE_REF 결정 ({kind})",
          any(f["code"] == "SLIDE_REF" for f in segs({}, {"slide": slide}, dur=30)) == (kind == "ref"))

print(f"\n통과 {ok} / 실패 {fail}")
sys.exit(1 if fail else 0)
