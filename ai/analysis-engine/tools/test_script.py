"""대본 태그 판정 확인: 정해 둔 상황마다 기대한 판정이 나오는지, 그리고
서버(analysis/script.py)와 브라우저(web/js/gestures.js)가 같은 판정을 내는지 대조한다.

실행: .venv/bin/python tools/test_script.py   (node 필요)
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis.script import analyze_script, evaluate_script, parse_script  # noqa: E402

SCRIPT = """# 제목은 건너뜀
[슬라이드 1]
[손 들기] 결론부터 말씀드리겠습니다.
저희는 여섯 달 안에 반복 문의를 / 바꾸겠습니다.
[양손 펼치기] 첫째, 세 곳에서 같은 답을 드립니다.
[팔 뻗기] 화면 오른쪽에 보시는 것처럼 넓힙니다.
[손바닥 펼침] 핵심을 설명하겠습니다.
[검지 들기] 이 문장은 말하지 않았습니다 정말로.
[박수] 없는 태그입니다."""

# (문장, 시작, 끝): 실제로 말한 것. 마지막 두 줄은 말하지 않음
SPOKEN = [("결론부터 말씀드리겠습니다", 2.0, 3.5), ("저희는 여섯 달 안에 반복 문의를 바꾸겠습니다", 4.0, 7.0),
          ("첫째 세 곳에서 같은 답을 드립니다", 8.0, 11.0), ("화면 오른쪽에 보시는 것처럼 넓힙니다", 12.0, 15.0),
          ("핵심을 설명하겠습니다", 17.0, 19.0)]
EXPECT = {"G01": "on_time", "G03": "missing", "G04": "late", "G05": "unknown", "G06": "speech_missing"}


def words():
    out = []
    for text, a, b in SPOKEN:
        ws = text.split()
        step = (b - a) / len(ws)
        out += [{"word": w, "start": round(a + i * step, 2), "end": round(a + (i + 1) * step, 2)} for i, w in enumerate(ws)]
    return out


def frames():
    out = []
    for i in range(220):
        t = round(i * 0.1, 2)
        g = "raise" if 2.2 <= t <= 3.0 else "extend" if 16.5 <= t <= 17.3 else None
        out.append({"t": t, "g": g, "gObs": True, "gQ": 0.9, "hk": [], "hObs": False, "hs": {}})
    return out


def main():
    w, f = words(), frames()
    py, _ = evaluate_script(parse_script(SCRIPT), w, f, 22.0)
    got = {r["id"]: r["status"] for r in py}
    node = subprocess.run(["node", "--input-type=module", "-e", f"""
import {{ parseScript, evaluateScript }} from "{(ROOT / 'web/js/gestures.js').as_uri()}";
const r = evaluateScript(parseScript({json.dumps(SCRIPT)}), {json.dumps(w)}, {json.dumps(f)}, 22);
console.log(JSON.stringify(Object.fromEntries(r.map((x) => [x.id, x.status]))));"""], capture_output=True, text=True)
    if node.returncode:
        print(node.stderr)
        sys.exit(1)
    js = json.loads(node.stdout)
    ok = True
    for k, want in EXPECT.items():
        line = f"{k} 기대 {want:15s} 파이썬 {got.get(k)!s:15s} 브라우저 {js.get(k)}"
        good = got.get(k) == want == js.get(k)
        ok &= good
        print(("✓ " if good else "✗ ") + line)
    report, events, metrics = analyze_script(SCRIPT, w, f, 22.0)
    print("잘못된 태그:", report["invalid"], "| 동작 구간:", [(e["type"], e["start"]) for e in events], "|", metrics)
    ok &= report["invalid"] == ["없는 태그입니다."]
    ok &= abs(metrics["script_gesture_rate"] - 1 / 3) < 1e-9  # 제때 1 / 판정 3 (missing·late 포함, unknown 제외)
    print("통과" if ok else "실패")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
