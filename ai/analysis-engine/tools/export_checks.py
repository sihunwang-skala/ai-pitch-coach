"""사람 채점용 시각 목록. python tools/export_checks.py [--blind] report.json ... > checks.csv"""
import argparse
from bisect import bisect_left
import csv
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import crosscheck, scenes


BLIND = ["row_id", "session_id", "video", "t0", "t1", "human_label", "human_note"]
METRICS = ["kind", "message_id", "quote", "gesture", "front_ratio", "loud_db_delta",
           "pitch_delta", "pause_before", "pause_after", "pointed", "looked"]


def number_rows(words, previous=None, following=None):
    """숫자가 단어 시각의 경계와 정확히 일치하는 쪽만 쉼을 계산한다."""
    tokens = [w["word"].strip() for w in words]
    text = " ".join(tokens)
    starts, ends = [], []
    pos = 0
    for token in tokens:
        starts.append(pos)
        pos += len(token)
        ends.append(pos)
        pos += 1
    cursor = 0
    for _, _, fragment in crosscheck.numbers_in(text):
        lo = text.find(fragment, cursor)
        if lo < 0:
            continue
        cursor = lo + len(fragment)
        i = bisect_left(ends, lo + 1)
        j = bisect_left(ends, cursor)
        before = after = None
        left = words[i-1] if i else previous
        right = words[j+1] if j + 1 < len(words) else following
        if lo == starts[i] and left is not None:
            before = round(max(0., words[i]["start"] - left["end"]), 6)
        if cursor == ends[j] and right is not None:
            after = round(max(0., right["start"] - words[j]["end"]), 6)
        yield dict(kind="number", quote=fragment, t0=words[i]["start"], t1=words[j]["end"],
                   pause_before=before, pause_after=after)


def observation_rows(report):
    sentences = {s["start"]: s for s in report.get("transcript", [])}
    words = report.get("words") or []
    starts = [w["start"] for w in words]
    rows = report.get("emphasis")
    if rows is None:  # 옛 리포트는 실제 메시지 인용 시각만 복원한다. 관측값은 비워 둔다.
        rows = [dict(message_id=c.get("id"), t0=c["t"], t1=sentences[c["t"]]["end"])
                for c in (report.get("messages") or {}).get("checks", [])
                if c.get("pass") and c.get("t") in sentences]
    seen_times = set()
    for event in rows:
        s = sentences.get(event["t0"], {})
        yield dict(kind="message" if event.get("message_id") else "numeric_sentence",
                   quote=s.get("text"), **{k:event.get(k) for k in
                   ("message_id", "t0", "t1", "gesture", "front_ratio", "loud_db_delta",
                    "pitch_delta", "pause_before", "pause_after")})
        span = event["t0"], event["t1"]
        if span not in seen_times:
            seen_times.add(span)
            lo, hi = (bisect_left(starts, t) for t in span)
            yield from number_rows(words[lo:hi], words[lo-1] if lo else None,
                                   words[hi] if hi < len(words) else None)
    deictic = report.get("deictic")
    if deictic is None:
        deictic = [dict(t0=s["start"], t1=s["end"], text=s["text"]) for s in sentences.values()
                   if scenes.DEICTIC.search(s["text"])]
    for row in deictic:
        yield dict(kind="deictic", t0=row["t0"], t1=row["t1"], quote=row.get("text"),
                   pointed=row.get("pointed"), looked=row.get("looked"))
    for finding in report.get("findings", []):
        if finding.get("code") in {"FACE_TOUCH", "GAZE_AWAY", "GOOD_GESTURE", "BODY_SWAY"}:
            yield dict(kind=finding["code"], t0=finding["start"], t1=finding["end"],
                       quote=finding.get("text"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--blind", action="store_true", help="시각과 빈 사람 채점 칸만 출력")
    args = parser.parse_args()
    fields = BLIND if args.blind else BLIND + METRICS
    output = csv.DictWriter(sys.stdout, fields, extrasaction="ignore")
    output.writeheader()
    for path in args.reports:
        report = json.loads(path.read_text(encoding="utf-8"))
        if not {"id", "transcript", "words"}.issubset(report):
            parser.error(f"{path.name}: 원래 회차의 전체 리포트가 필요합니다.")
        sid = report["id"]
        title = report.get("title") or sid
        if args.blind:
            recording = re.match(r"녹화\s*\d+", title)
            title = recording[0] if recording else sid
        for index, row in enumerate(observation_rows(report), 1):
            output.writerow(dict(row, row_id=f"{sid}-{index:04d}", session_id=sid,
                                 video=title))


if __name__ == "__main__":
    main()
