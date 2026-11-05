"""예시 리허설 데이터를 만든다.

- 음성: macOS `say`(유나 목소리)로 발표 원고를 읽힌다. 구간마다 속도·음량·멈춤을 바꿔
  '빠르게 말하는 구간', '머뭇거리는 구간', '말끝이 작아지는 구간'을 일부러 넣는다.
- 모션: 사람이 없으므로 MediaPipe가 내놓는 것과 같은 형식의 타임라인을 합성한다.
  시선이 벗어나는 구간, 손을 거의 안 쓰는 구간, 얼굴을 만지는 순간을 넣는다.

정답(원고, 의도한 문제 구간)을 samples/<이름>/truth.json에 같이 저장해서
STT 비교와 평가 결과 확인에 쓴다.

사용: .venv/bin/python tools/make_sample.py [--variant first|second|hanbit_first|hanbit_second]
  first  = 1회차(문제 많음), second = 2회차(빠른 말·시선 문제를 고친 버전)
  hanbit_first  = 한빛시 AI 민원 안내 제안(web/samples/hanbit_script.txt) 1회차:
                  메시지 M3(개인정보) 빠뜨림, 숫자 두 곳이 제안서와 다름(정답률 90%, 하루 370통),
                  "잠깐만요, 다시 하겠습니다" 다시 하기 1곳, 빠르게 말하는 구간
  hanbit_second = 같은 발표 2회차: 위 문제를 고친 버전
  한빛시 예시는 발표 건(예시 RFP·제안서)과 함께 쓴다: 이력 화면의 "한빛시 예시" 버튼
"""
import argparse
import json
import math
import random
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (원고, say 속도, 뒤에 둘 멈춤 초, 음량 배율)
SCRIPT_FIRST = [
    ("안녕하세요. 오늘은 회의록 자동화 도입을 제안드리려고 합니다.", 135, 0.6, 1.0),
    ("지금 우리 팀은 회의가 끝나면 삼십 분 넘게 회의록 정리에 시간을 쓰고 있습니다.", 135, 0.5, 1.0),
    ("지난 한 달 동안 기록을 살펴보니 회의 한 번에 평균 두 명이 정리에 참여했고, 그중 절반은 내용을 다시 확인하느라 시간을 더 썼습니다.", 135, 0.7, 1.0),
    # 빠르게 말하는 구간
    ("그래서 저희가 생각한 방법은 회의 음성을 바로 글로 바꾸고 결정 사항과 할 일을 자동으로 뽑아서 담당자에게 바로 보내 주는 것입니다 이렇게 하면 정리 시간이 거의 없어지고 빠뜨리는 일도 줄어들고 다음 회의 준비도 훨씬 쉬워집니다.", 215, 0.3, 1.0),
    ("비용도 크지 않습니다. 이미 쓰고 있는 화상회의 녹화 기능을 그대로 쓰기 때문에 새 장비를 살 필요가 없습니다.", 205, 0.6, 1.0),
    # 머뭇거리는 구간 (문장 중간 긴 멈춤 + 군말)
    ("음, 그 다음으로", 120, 1.8, 0.9),
    ("어, 보안 문제는", 120, 2.2, 0.9),
    ("회의 내용이 외부로 나가지 않도록 사내 서버에서만 처리하는 방식으로 진행하겠습니다.", 135, 0.8, 1.0),
    ("도입 일정은 다음 달 첫 주에 두 팀에서 먼저 시범 운영을 하고, 결과를 보고 전체로 넓히는 순서입니다.", 135, 0.7, 1.0),
    # 말끝이 작아지는 구간
    ("시범 운영에서는 정리 시간과 빠뜨린 할 일 수를 재서 효과를 확인하겠습니다.", 130, 0.6, 0.45),
    ("필요하면 기능을 더 줄여서 시작할 수도 있습니다.", 130, 0.9, 0.4),
    ("정리하면, 회의록 자동화로 매주 팀 전체가 다섯 시간 정도를 아낄 수 있습니다. 검토 부탁드립니다. 감사합니다.", 135, 0.5, 1.0),
]

# 2회차: 빠른 구간을 천천히, 머뭇거림 제거, 음량 유지
SCRIPT_SECOND = [
    (t, min(r, 140), (0.6 if p > 1.0 else p), max(v, 0.9))
    for (t, r, p, v) in SCRIPT_FIRST
    if not t.startswith(("음,", "어,"))
]
SCRIPT_SECOND.insert(5, ("다음으로 보안 문제는", 135, 0.5, 1.0))


def hanbit(variant):
    """한빛시 대본 → (원고, 속도, 멈춤, 음량) 목록."""
    import re
    lines = [re.sub(r"\[[^\]]*\]|/+", " ", l).replace("(이름)", "").strip()
             for l in (ROOT / "web" / "samples" / "hanbit_script.txt").read_text().splitlines()]
    lines = [re.sub(r"\s+", " ", l) for l in lines if l]
    out = []
    first = variant == "hanbit_first"
    for t in lines:
        if first and "개인정보를 한 글자도" in t:
            continue  # M3를 빠뜨린다
        if not first:
            t = t.replace("구십 퍼센트", "구십오 퍼센트").replace("삼백칠십 통", "삼백팔십 통")
        rate = 205 if first and ("셋째" in t or "상담사에게 연결될 때는" in t or "반복 문의의 절반만" in t) else (138 if first else 168)
        out.append((t, rate, 0.8 if first else 0.5, 1.0))
        if first and t.startswith("저희 제안의 핵심은"):
            # 다시 하기: 말을 꺼냈다가 멈추고 다시 시작한다
            out[-1] = ("저희 제안의 핵심은", 140, 1.6, 1.0)
            out.append(("잠깐만요, 다시 하겠습니다.", 150, 0.8, 1.0))
            out.append((t, 150, 0.5, 1.0))
    return out


def run(cmd):
    subprocess.run(cmd, check=True, capture_output=True)


def make_audio(script, out_wav: Path):
    """원고를 구간별로 읽히고 멈춤을 넣어 16kHz 모노 wav 하나로 잇는다."""
    parts = []
    timeline = []  # 구간별 시작·끝 시각 (정답 확인용)
    t = 0.0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i, (text, rate, pause, vol) in enumerate(script):
            aiff = tmp / f"s{i}.aiff"
            wav = tmp / f"s{i}.wav"
            run(["say", "-v", "Yuna", "-r", str(rate), "-o", str(aiff), text])
            run(["ffmpeg", "-y", "-i", str(aiff), "-ar", "16000", "-ac", "1",
                 "-af", f"volume={vol}", str(wav)])
            dur = float(subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", str(wav)], capture_output=True, text=True).stdout)
            sil = tmp / f"p{i}.wav"
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                 "-t", f"{pause}", str(sil)])
            parts += [wav, sil]
            timeline.append({"start": round(t, 2), "end": round(t + dur, 2),
                             "text": text, "rate": rate, "volume": vol})
            t += dur + pause
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts))
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
             "-ar", "16000", "-ac", "1", str(out_wav)])
    return timeline, t


def make_motion(duration, variant, seed=7):
    """MediaPipe 결과와 같은 형식(정규화 좌표 0~1)의 10Hz 타임라인을 합성한다."""
    rnd = random.Random(seed)
    frames = []
    first = variant == "first"
    gaze_away = [(22, 32), (60, 64)] if first else [(44, 45.5)]
    gesture_on = [(38, 58), (66, 78)] if first else [(10, 30), (36, 58), (64, 82)]
    face_touch = [(50, 52.5), (72, 74)] if first else []
    sway_on = [(62, 78)] if first else []
    for k in range(int(duration * 10)):
        t = k / 10
        inside = lambda spans: any(a <= t < b for a, b in spans)
        sway = 0.035 if inside(sway_on) else 0.006
        cx = 0.5 + sway * math.sin(t * 1.3) + rnd.gauss(0, 0.002)
        ls, rs = [cx + 0.1, 0.70], [cx - 0.1, 0.70]
        nose = [cx, 0.42]
        yaw = rnd.gauss(0, 4)
        pitch = rnd.gauss(0, 3)
        if inside(gaze_away):
            yaw, pitch = (34 + rnd.gauss(0, 3), 5) if t < 50 else (5, 28 + rnd.gauss(0, 3))
        if inside(gesture_on):
            amp = 0.12
            lw = [cx + 0.16 + amp * math.sin(t * 2.1), 0.62 + 0.06 * math.sin(t * 3.0)]
            rw = [cx - 0.16 - amp * math.sin(t * 1.7 + 1), 0.64 + 0.05 * math.cos(t * 2.6)]
            vis = 0.95
        else:
            lw = [cx + 0.12 + rnd.gauss(0, 0.003), 0.97]
            rw = [cx - 0.12 + rnd.gauss(0, 0.003), 0.97]
            vis = 0.35  # 손이 화면 아래쪽으로 내려가 잘 안 보임
        if inside(face_touch):
            rw = [nose[0] - 0.03, nose[1] + 0.05]
            vis = 0.9
        smile_spans = [(0, 7), (duration - 8, duration)] + ([] if first else [(40, 44)])
        smile = 0.45 if inside(smile_spans) else 0.08
        frames.append({
            "t": round(t, 2), "face": True, "yaw": round(yaw, 1), "pitch": round(pitch, 1),
            "smile": round(smile + rnd.gauss(0, 0.03), 3),
            "pose": True, "nose": nose, "ls": ls, "rs": rs,
            "lw": [round(v, 4) for v in lw], "rw": [round(v, 4) for v in rw],
            "lwVis": vis, "rwVis": vis,
        })
    truth = {"gaze_away": gaze_away, "gesture_on": gesture_on,
             "face_touch": face_touch, "sway_on": sway_on}
    return frames, truth


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=["first", "second", "hanbit_first", "hanbit_second"], default="first")
    args = ap.parse_args()
    script = (SCRIPT_FIRST if args.variant == "first" else SCRIPT_SECOND if args.variant == "second"
              else hanbit(args.variant))
    out = ROOT / "samples" / f"sample_{args.variant}"
    out.mkdir(parents=True, exist_ok=True)
    wav = out / "audio.wav"
    segs, dur = make_audio(script, wav)
    frames, motion_truth = make_motion(dur, "first" if args.variant.endswith("first") else "second")
    (out / "timeline.json").write_text(json.dumps({"fps": 10, "frames": frames}))
    (out / "truth.json").write_text(json.dumps({
        "script": " ".join(s["text"] for s in segs), "segments": segs,
        "motion": motion_truth, "duration": round(dur, 2)}, ensure_ascii=False, indent=1))
    print(f"{out}  {dur:.1f}초, 구간 {len(segs)}개")


if __name__ == "__main__":
    main()
