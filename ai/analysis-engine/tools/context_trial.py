"""13.2 맥락 실험. 입력 JSON은 [{"report": "report.json", "video": "recording.mp4"}].
python tools/context_trial.py input.json 새출력폴더 [--count 20] [--seed 1203]
채점자에게는 blind 폴더만 전달한다. key.csv는 제출 뒤에만 연다.
"""
import argparse
import csv
import json
from pathlib import Path
import random
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import audio, pipeline, scenes


def arms(report, sentence, check):
    old = report["messages"]
    other = [c for c in old["checks"] if c.get("t") != sentence["start"]]
    return (dict(report, messages=dict(old, checks=other)),
            dict(report, messages=dict(old, checks=other + [check])))


def select_samples(reports, count, seed):
    rng = random.Random(seed)
    groups = []
    for report in reports:
        checks = {c["t"]: c for c in report["messages"]["checks"]
                  if c.get("pass") and c.get("t") is not None}
        samples = [(report["id"], s, checks[s["start"]]) for s in report["transcript"]
                   if s["start"] in checks and 1 <= s["end"] - s["start"] <= 20]
        rng.shuffle(samples)
        groups.append(samples)
    rng.shuffle(groups)
    chosen = []
    while len(chosen) < count and any(groups):
        for group in groups:
            if group and len(chosen) < count:
                chosen.append(group.pop())
    rng.shuffle(chosen)
    return chosen


def assign_sides(count, seed):
    choices = [i % 2 == 0 for i in range(count)]
    random.Random(seed).shuffle(choices)
    return choices


def feedback(report, sentence, wav, levels, rubric):
    result = scenes.build(report, rubric, wav=wav, levels=levels)
    a, b = sentence["start"], sentence["end"]
    lines = []
    for item in report.get("findings", []):
        if item.get("type") == "improve" and a <= item["start"] < item["end"] <= b and item.get("text"):
            lines.append(item["text"])
    for row in result["scene_cards"]:
        if row["t0"] == a and row["t1"] == b:
            lines.append(row["observation"])
    for row in result["emphasis"]:
        if row["t0"] == a and row["t1"] == b:
            lines.append(row["observed"])
    return " / ".join(dict.fromkeys(lines)) or "이 구간에서 제시한 관찰·지적 없음"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--seed", type=int, default=1203)
    args = parser.parse_args()
    if args.count <= 0:
        parser.error("시료 수는 양수여야 합니다.")
    inputs = {}
    for pair in json.loads(args.manifest.read_text()):
        report = json.loads((args.manifest.parent / pair["report"]).read_text())
        if report["id"] in inputs:
            parser.error("같은 회차가 두 번 입력됐습니다.")
        inputs[report["id"]] = report, args.manifest.parent / pair["video"]
    samples = select_samples([r for r, _ in inputs.values()], args.count, args.seed)
    if len(samples) != args.count:
        parser.error(f"대상 문장이 부족합니다 ({len(samples)}/{args.count}).")
    args.out.mkdir(exist_ok=False)
    blind = args.out / "blind"
    blind.mkdir()
    sides = assign_sides(len(samples), args.seed + 1)
    rubric = pipeline.load_rubric()
    rows, key = [], []
    for sid, (report, video) in inputs.items():
        wav = audio.load_audio(video)
        if abs(len(wav) / audio.SR - report["duration"]) > 1:
            raise ValueError(f"영상과 리포트 길이가 다릅니다: {sid}")
        levels = audio.voiced_mask(wav)
        for i, (sample_id, s, check) in enumerate(samples):
            if sample_id != sid:
                continue
            code = f"T{i+1:02}"
            normal, tagged = arms(report, s, check)
            a, b = (feedback(r, s, wav, levels, rubric) for r in (normal, tagged))
            x, y = (b, a) if sides[i] else (a, b)
            start = max(0., s["start"] - 1)
            duration = min(report["duration"], s["end"] + 1) - start
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(start), "-i", str(video),
                            "-t", str(duration), "-map", "0:a:0", "-vn", "-ar", str(audio.SR), "-ac", "1",
                            "-map_metadata", "-1", str(blind / (code + ".wav"))], check=True)
            rows.append([code, round(s["start"]-start, 3), round(s["end"]-start, 3), x, y, "", "", "", ""])
            key.append([code, sid, check["id"], s["start"], s["end"], "A" if sides[i] else "B", a == b])
    for path, header, records in [
            (blind/"판정.csv", ["원음", "구간시작(초)", "구간끝(초)", "출력A", "출력B", "듣고 먼저 적은 낱말",
                              "A의 잘못된 지적 수", "B의 잘못된 지적 수", "애매·이유"], rows),
            (args.out/"key.csv", ["원음", "회차", "메시지", "원래시작", "원래끝", "핵심메시지인쪽", "출력동일"], key)]:
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(sorted(records))
    (blind/"진행.txt").write_text("판정 전에 예상 결과를 별도로 적어 주세요. T번호별 원음을 먼저 듣고 두드러진 낱말을 적으세요. "
                                "다음으로 A·B를 읽고 원음과 맞지 않는 지적 수와 이유를 각각 표시하세요. "
                                "동일한 문구는 같은 기준으로 평가하고 듣기만으로 판단하기 어려운 주장은 애매로 기록해 주세요.\n")


if __name__ == "__main__":
    main()
