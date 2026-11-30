"""사람 정답 SRT와 엔진 report.json을 발화별로 비교한다. 모델 호출 없이 실행한다."""
import argparse
from collections import Counter, defaultdict
from random import Random
from difflib import SequenceMatcher
from itertools import groupby
import unicodedata

import numpy as np
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis.audio import FILLERS, FILLER_MARKERS
from analysis import crosscheck


def seconds(stamp):
    match = re.fullmatch(r"(\d+):([0-5]\d):([0-5]\d),(\d{3})", stamp.strip())
    if not match:
        raise ValueError(f"SRT 시각을 읽을 수 없습니다: {stamp}")
    h, m, s, ms = map(int, match.groups())
    return h * 3600 + m * 60 + s + ms / 1000


def read_cues(path):
    cues = []
    content = path.read_text(encoding="utf-8-sig").strip()
    if not content:
        raise ValueError("정답 SRT에 발화가 없습니다.")
    for n, block in enumerate(re.split(r"\n\s*\n", content), 1):
        parts = block.splitlines()
        try:
            index, interval, *lines = parts
            start, end = map(seconds, interval.split(" --> "))
            if not index.isdecimal() or not lines or end <= start or (cues and start < cues[-1]["end"]):
                raise ValueError()
        except ValueError as exc:
            raise ValueError(f"SRT {n}번 블록의 번호·시각·본문을 확인해 주세요.") from exc
        cues.append(dict(start=start, end=end, reference=" ".join(lines)))
    return cues


def tokens(text):
    numbers = []
    for value, unit, fragment, start, _ in crosscheck._scan(text):
        # 앞 한글 낱말에 붙은 '만'은 조사다. 원문 위치를 확인해 같은 문장의 독립된 '만 개'는 보존한다.
        if fragment.startswith("만") and start > 0 and "가" <= text[start - 1] <= "힣":
            continue
        numbers.append((value, unit))
    fillers = [word for word in re.findall(r"\w+", text) if word in FILLERS or word in FILLER_MARKERS]
    return numbers, fillers


def difference(reference, recognized):
    expected, actual = Counter(reference), Counter(recognized)
    return dict(matched=list((expected & actual).elements()),
                missing=list((expected - actual).elements()),
                extra=list((actual - expected).elements()))


def number_alignment(reference, recognized):
    """숫자·단위 쌍을 발화 순서로 정렬한다. 비용 동률이면 같은 위치의 대체를 우선한다."""
    height, width = len(reference), len(recognized)
    cost = [list(range(width + 1))]
    for i, expected in enumerate(reference, 1):
        row = [i]
        for j, actual in enumerate(recognized, 1):
            row.append(min(cost[-1][j - 1] + (expected != actual),
                           cost[-1][j] + 1, row[-1] + 1))
        cost.append(row)
    aligned = []
    i, j = height, width
    while i or j:
        if i and j and cost[i][j] == cost[i-1][j-1] + (reference[i-1] != recognized[j-1]):
            aligned.append((reference[i-1], recognized[j-1]))
            i -= 1
            j -= 1
        elif i and cost[i][j] == cost[i-1][j] + 1:
            aligned.append((reference[i-1], None))
            i -= 1
        else:
            aligned.append((None, recognized[j-1]))
            j -= 1
    aligned.reverse()
    detail = dict(matched=[a for a, b in aligned if a == b],
                  missing=[a for a, b in aligned if a is not None and a != b],
                  extra=[b for a, b in aligned if b is not None and a != b])
    inserted = sum(a is None for a, b in aligned)
    return detail, inserted


def compare_text(reference, recognized):
    nums, fillers = tokens(reference)
    got_nums, got_fillers = tokens(recognized)
    numbers, inserted = number_alignment(nums, got_nums)
    return dict(reference=reference, recognized=recognized, numbers=numbers, inserted_numbers=inserted,
                fillers=difference(fillers, got_fillers))


def assign_words(cues, words):
    """같은 낱말이 같은 순서로 나오는 곳을 먼저 잇고 나머지는 겹친 시간으로 배정한다."""
    expected = [(characters(token), i) for i, cue in enumerate(cues) for token in cue["reference"].split()]
    anchors = {}
    matcher = SequenceMatcher(None, [token for token, _ in expected],
                              [characters(w["word"]) for w in words], autojunk=False)
    for ref, hyp, size in matcher.get_matching_blocks():
        for offset in range(size):
            anchors[hyp + offset] = expected[ref + offset][1]

    owners = []
    for j, w in enumerate(words):
        start, end = w["start"], w.get("end", w["start"])
        def distance(c):
            return max(c["start"] - end, start - c["end"], 0)
        anchor = anchors.get(j)
        # [설계값] 1초 이내면 사람이 찍은 경계의 오차로 본다. 멀리 반복된 낱말은 끌어오지 않는다.
        if anchor is not None and distance(cues[anchor]) <= 1:
            owners.append(anchor)
            continue
        def rank(i):
            c = cues[i]
            overlap = max(0, min(c["end"], end) - max(c["start"], start))
            return (-overlap, distance(c), abs((start + end) - (c["start"] + c["end"])))
        best = min(range(len(cues)), key=rank)
        owners.append(best if distance(cues[best]) <= 1 else None)
    return owners


def evaluate(cues, words):
    words = sorted(words, key=lambda w: w["start"])
    owners = assign_words(cues, words)
    grouped = defaultdict(list)
    for word, owner in zip(words, owners):
        grouped[owner].append(word)
    rows = [dict(cue, **compare_text(cue["reference"], " ".join(w["word"].strip() for w in grouped[i])))
            for i, cue in enumerate(cues)]
    return dict(utterances=rows, outside_words=grouped[None], word_owners=owners)


def characters(text, hangul=False):
    text = unicodedata.normalize("NFC", text).casefold()
    return re.sub(r"[^가-힣]" if hangul else r"[^가-힣a-z0-9]", "", text)


def edits(reference, hypothesis):
    """최소 편집 거리와 그 경로의 삽입 수. 동률이면 삽입이 적은 경로를 고른다."""
    if reference == hypothesis:
        return 0, 0
    prev = [(n, n) for n in range(len(hypothesis) + 1)]
    for i, original in enumerate(reference, 1):
        row = [(i, 0)]
        for j, observed in enumerate(hypothesis, 1):
            d, ins = prev[j - 1]
            deletion = prev[j]
            insertion = row[-1]
            row.append(min((d + (original != observed), ins), (deletion[0] + 1, deletion[1]),
                           (insertion[0] + 1, insertion[1] + 1)))
        prev = row
    return prev[-1]


def term_mentions(text, terms):
    # 긴 이름을 먼저 소비해 한 발화를 정식 이름과 약칭으로 두 번 세지 않는다.
    aliases = {}
    for term, variants in terms.items():
        for name in [term, *variants]:
            key = name.strip().casefold()
            if not key or (key in aliases and aliases[key] != term):
                raise ValueError(f"빈 이름 또는 중복 용어 별칭: {name}")
            aliases[key] = term
    if not aliases:
        return []
    pattern = "|".join(re.escape(n) for n in sorted(aliases, key=len, reverse=True))
    return [aliases[m.group()] for m in re.finditer(r"(?<![a-z0-9가-힣])(?:" + pattern + r")(?![a-z0-9])",
                                                    text.casefold())]


def measurements(row, terms):
    ref, hyp = row["reference"], row["recognized"]
    counts = Counter()
    for name, hangul in (("all", False), ("ko", True)):
        a, b = characters(ref, hangul), characters(hyp, hangul)
        errors, inserted = edits(a, b)
        counts.update({name + "_length": len(a), name + "_errors": errors, name + "_insert": inserted})
    row["terms"] = difference(term_mentions(ref, terms), term_mentions(hyp, terms))
    for kind in ("numbers", "fillers", "terms"):
        for k, v in row[kind].items():
            counts[kind + "_" + k] = len(v)
    counts["numbers_inserted"] = row["inserted_numbers"]
    return counts


def metric_values(c):
    def ratio(n, d):
        return n / d if d else None
    def recall(k):
        return ratio(c[k + "_matched"], c[k + "_matched"] + c[k + "_missing"])
    return {"cer": ratio(c["all_errors"], c["all_length"]),
            "cer_hangul": ratio(c["ko_errors"], c["ko_length"]),
            "insertion_rate": ratio(c["all_insert"], c["all_length"]),
            "term_recall": recall("terms"), "unspoken_term_mentions": c["terms_extra"],
            "number_value_unit_accuracy": ratio(c["numbers_matched"], c["numbers_matched"] + c["numbers_missing"] + c["numbers_inserted"]),
            "number_recall": recall("numbers"),
            "number_precision": ratio(c["numbers_matched"], c["numbers_matched"] + c["numbers_extra"]),
            "inserted_numbers": c["numbers_inserted"],
            "filler_recall": recall("fillers"),
            "filler_precision": ratio(c["fillers_matched"], c["fillers_matched"] + c["fillers_extra"])}


def summarize(units, repetitions, recording_counts=None):
    def aggregate(sample):
        counts = Counter()
        for unit in sample:
            counts.update(unit)
        return metric_values(counts)
    point = aggregate(units if recording_counts is None else recording_counts)
    if not units:
        return {k: {"value": None, "ci95": None} for k in point}
    draws = defaultdict(list)
    rng = Random(42)
    for _ in range(repetitions):
        for key, value in aggregate(rng.choices(units, k=len(units))).items():
            if value is not None:
                draws[key].append(value)
    return {k: {"value": v, "ci95": list(np.percentile(draws[k], [2.5, 97.5])) if draws[k] else None}
            for k, v in point.items()}


def assess(srt, report, terms, uncertain):
    cues = read_cues(srt)
    unknown = set(uncertain) - set(range(1, len(cues) + 1))
    if unknown:
        raise ValueError(f"없는 발화 순번: {sorted(unknown)}")
    words = sorted(json.loads(report.read_text(encoding="utf-8"))["words"], key=lambda w: w["start"])
    result = evaluate(cues, words)
    units = []
    for i, row in enumerate(result["utterances"], 1):
        row["uncertain"] = i in uncertain
        if not row["uncertain"]:
            units.append(measurements(row, terms))
    # 정답 바깥의 삽입은 인접 발화에 귀속해 부트스트랩 표본 크기를 유지한다.
    if units:
        valid = [row for row in result["utterances"] if not row["uncertain"]]
        gaps = defaultdict(list)
        for word in result["outside_words"]:
            t = word["start"]
            nearest = min(range(len(valid)), key=lambda i: max(valid[i]["start"] - t, t - valid[i]["end"], 0))
            gaps[nearest].append(word["word"].strip())
        for i, group in gaps.items():
            hyp = " ".join(group)
            units[i].update(measurements(compare_text("", hyp), terms))
    # 전체 지표는 평가 가능한 연속 구간의 글을 연결해 계산한다. 단어 경계·SRT 경계를 넘는 오류도 한 번만 센다.
    # 불확실 구간 양편은 분리해 제외된 말의 앞뒤가 하나의 숫자나 용어로 이어지지 않게 한다.
    segments = {}
    for valid_run, run in groupby(enumerate(cues), key=lambda pair: pair[0]+1 not in uncertain):
        indices = [i for i, _ in run]
        if valid_run:
            for i in indices:
                segments[i] = indices[0]
    refs, hyps = defaultdict(list), defaultdict(list)
    for i, group in segments.items():
        refs[group].append(cues[i]["reference"])
    for word, owner in zip(words, result.pop("word_owners")):
        if owner is None and segments:
            t = word["start"]
            owner = min(segments, key=lambda i: max(cues[i]["start"] - t, t - cues[i]["end"], 0))
        if owner in segments:
            hyps[segments[owner]].append(word["word"].strip())
    total = Counter()
    for group, lines in refs.items():
        total.update(measurements(compare_text(" ".join(lines), " ".join(hyps[group])), terms))
    result["recording_counts"] = total
    return result, units


def markdown(groups):
    lines = ["| 조건 | 발화 수 | 지표 | 측정값 | 95% 구간 |", "|---|---:|---|---:|---|"]
    for group in groups:
        label = ", ".join(f"{k}={v}" for k, v in sorted(group["labels"].items())) or "전체"
        for metric, data in group["metrics"].items():
            interval = data["ci95"]
            value = "측정 불가" if data["value"] is None else format(data["value"], ".4g")
            bounds = "—" if interval is None else " ~ ".join(format(x, ".4g") for x in interval)
            lines.append(f"| {label.replace('|', '/')} | {group['utterances']} | {metric} | {value} | {bounds} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("srt", type=Path, nargs="?")
    parser.add_argument("report", type=Path, nargs="?")
    parser.add_argument("--manifest", type=Path, help="조건별 여러 시험을 담은 JSON")
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--bootstrap", type=int, default=1000)
    args = parser.parse_args()
    if args.bootstrap < 1:
        parser.error("--bootstrap은 양수여야 합니다")
    if args.manifest and not (args.srt or args.report):
        base = args.manifest.parent
        cases = json.loads(args.manifest.read_text(encoding="utf-8"))["cases"]
    elif args.srt and args.report and not args.manifest:
        base = Path.cwd()
        cases = [dict(srt=args.srt, report=args.report)]
    else:
        parser.error("SRT와 리포트 한 쌍 또는 --manifest가 필요합니다")
    groups, totals, results = defaultdict(list), defaultdict(list), []
    for case in cases:
        labels = case.get("labels", {})
        detail, units = assess(base / case["srt"], base / case["report"], case.get("terms", {}),
                               case.get("uncertain", []))
        condition = tuple(sorted(labels.items()))
        totals[condition].append(detail.pop("recording_counts"))
        results.append(dict(srt=str(case["srt"]), labels=labels, **detail))
        groups[condition].extend(units)
    summary = [dict(labels=dict(labels), utterances=len(units), metrics=summarize(units, args.bootstrap, totals[labels]))
               for labels, units in groups.items()]
    if args.markdown:
        args.markdown.write_text(markdown(summary) + "\n", encoding="utf-8")
    print(json.dumps(dict(groups=summary, recordings=results), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
