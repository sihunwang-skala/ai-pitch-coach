"""녹화 가이드(버전 A/B/C) 정답지와 분석 결과를 슬라이드 구간별로 맞춰 보는 도구.

슬라이드를 넘긴 시각 기록이 없으므로, 대본의 각 슬라이드 첫 문장을 전사문에서 찾아 구간을 나눈다.
사용: python tools/guide_eval.py <세션ID> <대본.txt> [...]   (대본은 [슬라이드 N · 제목] 줄로 나뉜 형식)
출력: 구간별 지표 표 + 버전 추정 근거 (화면·영상은 보지 않고 report.json·timeline.json의 숫자와 글자만 씀)
"""
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SESS = ROOT / "data" / "sessions"
sys.path.insert(0, str(ROOT))
from analysis import timeline  # noqa: E402


def norm(s):
    return re.sub(r"[^가-힣A-Za-z0-9]", "", s).lower()


def load_script(path):
    secs, cur = [], None
    for line in Path(path).read_text().splitlines():
        m = re.match(r"\[슬라이드 (\d+) · (.*)\]", line)
        if m:
            cur = {"n": int(m.group(1)), "title": m.group(2), "lines": []}
            secs.append(cur)
        elif cur is not None and line.strip():
            cur["lines"].append(line.strip())
    return secs


def section_starts(words, secs):
    """각 슬라이드 첫 두 문장(앞 25글자)을 전사 단어열에서 순서대로 찾는다."""
    chars, owner = "", []
    for i, w in enumerate(words):
        n = norm(w["word"])
        chars += n
        owner += [i] * len(n)
    starts, pos = [], 0
    for k, s in enumerate(secs):
        if k == 0:
            starts.append(0.0)
            continue
        key = norm(" ".join(s["lines"][:2]))[:25]
        best, bi = 0, None
        hi = len(chars) - len(key)
        for j in range(pos, max(pos, hi) + 1, 2):
            r = SequenceMatcher(None, key, chars[j:j + len(key)], autojunk=False).ratio()
            if r > best:
                best, bi = r, j
        if bi is None or best < 0.45:
            starts.append(None)
            continue
        pos = bi + len(key) // 2
        starts.append(words[owner[bi]]["start"])
    return starts


def summarize(sid, script_path):
    d = SESS / sid
    r = json.loads((d / "report.json").read_text())
    tl = timeline.normalize(json.loads((d / "timeline.json").read_text()), r["duration"], stored=True)
    secs = load_script(script_path)
    starts = section_starts(r["words"], secs)
    dur = r["duration"]
    # 못 찾은 구간 시작은 앞뒤 사이로 채운다
    for i, s in enumerate(starts):
        if s is None:
            nxt = next((x for x in starts[i + 1:] if x is not None), dur)
            starts[i] = (starts[i - 1] + nxt) / 2 if i else 0.0
    bounds = list(zip(starts, starts[1:] + [dur]))
    ev, ser, frames = r["events"], r["series"], tl.get("frames") or []
    rows = []
    for s, (a, b) in zip(secs, bounds):
        inn = lambda t: a <= t < b
        fr = [f for f in frames if inn(f["t"])]
        face = np.mean([bool(f.get("face")) for f in fr]) if fr else float("nan")
        away = sum(min(g["end"], b) - max(g["start"], a) for g in ev["gaze_away"] if g["end"] > a and g["start"] < b)
        sec = lambda key: [v for i, v in enumerate(ser[key]) if v is not None and inn(i + 0.5)]
        pitch = [p for p in sec("pitch") if p]
        sw = [f["nose"][0] for f in fr if f.get("pose") and f.get("nose")]
        rows.append({
            "slide": s["n"], "title": s["title"][:10], "start": round(a, 1), "len": round(b - a, 1),
            "fillers": sum(inn(x["t"]) for x in ev["fillers"]),
            "hes": [round(h["end"] - h["start"], 1) for h in ev["hesitations"] if inn(h["start"])],
            "spm": round(np.mean(sec("spm")) if sec("spm") else 0),
            "spm_max": round(max(sec("spm"), default=0)),
            "db": round(float(np.median(sec("db"))), 1) if sec("db") else None,
            "pitch_sd": round(float(np.std(12 * np.log2(np.array(pitch) / np.median(pitch)))), 1) if len(pitch) > 5 else None,
            "face": round(float(face), 2),
            "gaze_away": round(away / max(b - a, 1e-6), 2),
            "sway_sd": round(float(np.std(sw)), 3) if len(sw) > 5 else None,
            "gestures": sum(inn(x.get("t", x.get("start", -1))) for x in ev["gestures"]),
            "touch": sum(inn(x.get("t", x.get("start", -1))) for x in ev["face_touches"]),
            "quiet": sum(inn(x.get("t", x.get("start", -1))) for x in ev["quiet"]),
            "findings": [f["text"] for f in r["findings"] if f["start"] < b and f.get("end", f["start"]) > a and f["type"] == "improve"],
        })
    return r, rows


def main():
    sid, script = sys.argv[1], sys.argv[2]
    r, rows = summarize(sid, script)
    print(f"## {r['title']}  ({sid}, {r['duration']:.0f}초, 총점 {r['total']})")
    print(f"첫 문장: {r['transcript'][1]['text'] if len(r['transcript']) > 1 else ''}")
    for x in rows:
        f = "; ".join(x.pop("findings"))
        print(json.dumps(x, ensure_ascii=False), "|", f[:200])


if __name__ == "__main__":
    main()
